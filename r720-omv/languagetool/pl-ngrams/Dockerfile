# LanguageTool with the Polish n-gram rule added. Built by compose from
# ../compose.yaml (run_build in ../../../stacks.toml) and run as
# languagetool-pl-ngrams:latest.
#
# Why: stock LanguageTool reads n-gram data for English, German and a few more
# languages, but not for Polish: its Polish class has no language-model hook
# and there is no confusion rule or word list. The Polish index in
# /Data/IT/languagetool_ngrams/pl (built 2026-12-11) does nothing without
# this. With it, LanguageTool flags a valid word typed for a similar one:
# "pojechaliśmy nad może" (morze), "Wiem, ze chciał" (że), "Ja tez" (też).
#
# What it changes (src/ mirrors languagetool-language-modules/pl of the
# LanguageTool sources):
#   * Polish.java: extends LanguageWithModel and offers the confusion rule;
#   * PolishConfusionProbabilityRule.java: LanguageTool's standard confusion
#     rule, as English and Russian use it;
#   * confusion_sets.txt: 894 measured word pairs with their thresholds.
# The build compiles the two classes against the jars inside the stock image
# and puts them, with the word list, in /LanguageTool, which comes before the
# jars on the server's class path.
#
# Polish.java is LanguageTool 6.8's file plus the change, so the base image
# is pinned to 6.8 in ../compose.yaml. On a newer LanguageTool it would undo
# whatever that release changed in Polish.java. To upgrade: apply the patch to
# the new release's Polish.java, copy the result here, then move the pin.
#
# The patch, how the word pairs were measured and how the n-gram data was
# built: github.com/Dinth/languagetool-ngrams-pl (private for now; this folder
# is a copy of its languagetool-patch/, so change it there first).
#
# compose.yaml passes the pinned image; the default keeps a bare
# `docker build` and the CI scan working and has to say the same.
ARG LT_IMAGE=erikvl87/languagetool:6.8-dockerupdate-1

FROM ${LT_IMAGE} AS stock

FROM eclipse-temurin:17-jdk-alpine AS build
COPY --from=stock /LanguageTool /LanguageTool
COPY src/main/java /src
RUN mkdir /out \
 && javac -encoding UTF-8 \
      -cp "/LanguageTool:/LanguageTool/languagetool-server.jar:/LanguageTool/libs/*" \
      -d /out \
      /src/org/languagetool/language/Polish.java \
      /src/org/languagetool/rules/pl/PolishConfusionProbabilityRule.java

FROM ${LT_IMAGE}
COPY --from=build --chown=languagetool:languagetool /out/ /LanguageTool/
COPY --chown=languagetool:languagetool src/main/resources/ /LanguageTool/
# Same user as the stock image; stated so the last stage shows it.
USER languagetool
