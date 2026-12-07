<?php

// Start-time patch run by the entrypoint in compose.yaml: attaches
// ollama-tools-format.php (see its header) as Guzzle middleware on laravel/ai's
// Ollama HTTP client. Idempotent. Handles both layouts seen so far; on anything
// else it prints a WARNING and leaves the file alone, so the app runs stock.

$f = '/app/vendor/laravel/ai/src/Gateway/Ollama/Concerns/CreatesOllamaClient.php';
$mw = "->withMiddleware(require '/opt/pricebuddy-patches/ollama-tools-format.php')";
$s = file_get_contents($f);

if ($s === false) {
    echo "WARNING: tools+format patch: $f not found - running UNPATCHED\n";
    exit(0);
}

if (str_contains($s, 'ollama-tools-format.php')) {
    echo "tools+format patch: already patched\n";
    exit(0);
}

// PriceBuddy <= 1.0.x: the client chain ended in `->throw();`.
if (substr_count($s, '->throw();') === 1) {
    file_put_contents($f, str_replace('->throw();', '->throw()'.$mw.';', $s));
    echo "tools+format patch: patched (throw anchor)\n";
    exit(0);
}

// PriceBuddy 1.1.x: client() is `return $this->createClient(...args...\n        );`
// and the shared helper ends the chain itself.
$open = 'return $this->createClient(';
$close = "\n        );";
$start = strpos($s, $open);
$end = $start === false ? false : strpos($s, $close, $start);
if (substr_count($s, $open) === 1 && $end !== false) {
    $at = $end + strlen($close) - 1; // position of the ';'
    file_put_contents($f, substr($s, 0, $at).$mw.substr($s, $at));
    echo "tools+format patch: patched (createClient anchor)\n";
    exit(0);
}

echo "WARNING: tools+format patch anchor not found - running UNPATCHED\n";
