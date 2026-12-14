#!/usr/bin/env bash
# Build crsdk-cohort-stats-<version>.jar, the JAR analysis of examples/demo_oq (see README.md).
#
#   bash examples/demo_oq/jar_analysis/build.sh [OUT_DIR]      # default OUT_DIR: ../seed/jars
#
# Needs JDK 17+ (javac, jar, java; present on Databricks serverless) and network access to Maven
# Central for the two compile-only dependencies, which are checked against Maven's .sha1 files and
# never packaged. Steps: compile for Java 17, run the offline checks (CohortStatsCheck), package a
# reproducible JAR (fixed timestamps, so the sha256 pinned in ../seed/seed_files.json stays stable),
# print its sha256. A versioned JAR is never overwritten with different content (FORCE=1 overrides).
set -euo pipefail

VERSION="1.0.0"
NAME="crsdk-cohort-stats"
MAIN_CLASS="com.databricks.crsdk.demo.CohortStats"
DBCONNECT_VERSION="17.3.2"   # Databricks Connect for serverless environment 4 (Scala 2.13, JDK 17)
SCALA_VERSION="2.13.16"
JAR_DATE="2026-12-14T00:00:00Z"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${1:-$HERE/../seed/jars}"
CACHE="${CRSDK_BUILD_CACHE:-/tmp/crsdk-jar-build}"
MAVEN="https://repo1.maven.org/maven2"
mkdir -p "$CACHE/deps" "$OUT_DIR"

fetch() {  # fetch <group path> <artifact> <version>: download once, verify against Maven's .sha1
  local url="$MAVEN/$1/$2/$3/$2-$3.jar" file="$CACHE/deps/$2-$3.jar" want got
  [ -s "$file" ] || curl -fsSL -o "$file" "$url"
  want="$(curl -fsSL "$url.sha1" | cut -c1-40)"
  got="$(sha1sum "$file" | cut -c1-40)"
  if [ "$want" != "$got" ]; then
    echo "error: $2-$3.jar sha1 $got does not match Maven Central ($want)" >&2; rm -f "$file"; exit 1
  fi
  echo "$file"
}

DBC="$(fetch com/databricks databricks-connect_2.13 "$DBCONNECT_VERSION")"
SCALA="$(fetch org/scala-lang scala-library "$SCALA_VERSION")"
CP="$DBC:$SCALA"

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
javac --release 17 -Xlint:all -encoding UTF-8 -cp "$CP" -d "$WORK/classes" \
  $(find "$HERE/src/main/java" -name '*.java' | sort)
javac --release 17 -Xlint:all -encoding UTF-8 -cp "$CP:$WORK/classes" -d "$WORK/test-classes" \
  $(find "$HERE/src/test/java" -name '*.java' | sort)
java -cp "$WORK/classes:$WORK/test-classes:$CP" com.databricks.crsdk.demo.CohortStatsCheck

cat > "$WORK/MANIFEST.MF" <<EOF
Main-Class: $MAIN_CLASS
Implementation-Title: $NAME
Implementation-Version: $VERSION
Created-By: Clean Rooms SDK demo_oq jar_analysis/build.sh (JDK 17, Databricks Connect $DBCONNECT_VERSION provided)
EOF
BUILT="$WORK/$NAME-$VERSION.jar"
jar --create --date="$JAR_DATE" --file "$BUILT" --manifest "$WORK/MANIFEST.MF" -C "$WORK/classes" .

MAJOR="$(javap -v -cp "$BUILT" "$MAIN_CLASS" | awk '/major version/ {print $3}')"
[ "$MAJOR" = "61" ] || { echo "error: class file major version $MAJOR, expected 61 (Java 17)" >&2; exit 1; }

TARGET="$OUT_DIR/$NAME-$VERSION.jar"
NEW_SHA="$(sha256sum "$BUILT" | cut -c1-64)"
if [ -e "$TARGET" ] && [ "$(sha256sum "$TARGET" | cut -c1-64)" != "$NEW_SHA" ] && [ "${FORCE:-0}" != "1" ]; then
  echo "error: $TARGET exists with different content; bump VERSION instead of overwriting (or FORCE=1)" >&2
  exit 1
fi
cp "$BUILT" "$TARGET"
echo "built $TARGET"
echo "sha256 $NEW_SHA"
echo "main class $MAIN_CLASS (class file major $MAJOR = Java 17)"
