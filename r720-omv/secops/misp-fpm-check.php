<?php
// misp-fpm-check.php
//
// Purpose:      Health check for the misp container: ask PHP-FPM on :9002 for
//               its status page over FastCGI, the way misp-nginx talks to it,
//               and require a real answer. Upstream's check only opens the
//               TCP port, which stays open while every worker is hung or the
//               pool is wedged. The status page is answered by the same pool
//               as MISP itself, starts no PHP session and touches neither the
//               database nor Redis (those have their own checks).
//               The image has php but no cgi-fcgi, hence this tiny client.
// Usage:        php /opt/healthcheck/misp-fpm-check.php   (exit 0 = healthy)
// Author:       AI
declare(strict_types=1);

$s = @stream_socket_client('tcp://127.0.0.1:9002', $errno, $errstr, 5);
if (!$s) {
    fwrite(STDERR, "FPM connect failed: $errstr\n");
    exit(1);
}
stream_set_timeout($s, 8);

function rec(int $type, string $content): string
{
    // version 1, request id 1, no padding
    return pack('CCnnCx', 1, $type, 1, strlen($content), 0) . $content;
}

function nv(string $k, string $v): string
{
    $len = fn(int $n) => $n < 128 ? chr($n) : pack('N', $n | 0x80000000);
    return $len(strlen($k)) . $len(strlen($v)) . $k . $v;
}

$params = '';
foreach ([
    'SCRIPT_FILENAME' => '/fpm-status',
    'SCRIPT_NAME' => '/fpm-status',
    'REQUEST_URI' => '/fpm-status',
    'QUERY_STRING' => '',
    'REQUEST_METHOD' => 'GET',
    'SERVER_PROTOCOL' => 'HTTP/1.1',
    'GATEWAY_INTERFACE' => 'CGI/1.1',
    'REMOTE_ADDR' => '127.0.0.1',
] as $k => $v) {
    $params .= nv($k, $v);
}

// BEGIN_REQUEST (role responder, no keep-alive), PARAMS, empty PARAMS, empty STDIN
fwrite($s, rec(1, pack('nCx5', 1, 0)) . rec(4, $params) . rec(4, '') . rec(5, ''));

$out = '';
while (!feof($s)) {
    $h = fread($s, 8);
    if ($h === false || strlen($h) < 8) {
        break;
    }
    $r = unpack('Cver/Ctype/nid/nlen/Cpad/Cres', $h);
    $body = $r['len'] ? (string) stream_get_contents($s, $r['len']) : '';
    if ($r['pad']) {
        fread($s, $r['pad']);
    }
    if ($r['type'] === 6) {
        $out .= $body;            // STDOUT
    } elseif ($r['type'] === 3) {
        break;                    // END_REQUEST
    }
}
fclose($s);

if (preg_match('/^pool:\s+\S+/m', $out) && preg_match('/^active processes:\s+\d+/m', $out)) {
    exit(0);
}
fwrite(STDERR, 'FPM gave no status answer: ' . substr(trim($out), 0, 120) . "\n");
exit(1);
