# Multi-stage build for Kshetrapal core-api (Spring Boot, JDK 25).
# Build context is the repo root so we can pull both the service sources and
# any shared files. Produced image runs as a non-root user and ships a
# HEALTHCHECK that hits Spring Boot Actuator.

# ---------- build ----------
FROM maven:3.9-eclipse-temurin-25 AS build
WORKDIR /src

# Cache dependencies first
COPY services/core-api/pom.xml ./pom.xml
RUN mvn -q -B -e -DskipTests dependency:go-offline

# Then the sources
COPY services/core-api/src ./src
RUN mvn -q -B -DskipTests package \
 && cp target/*.jar /tmp/app.jar

# ---------- runtime ----------
FROM eclipse-temurin:25-jre
WORKDIR /app

# Non-root user (quality gate: Dockerfile must declare USER)
RUN groupadd --system app && useradd --system --gid app --home /app app \
 && apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

COPY --from=build /tmp/app.jar /app/app.jar
RUN chown -R app:app /app
USER app

ENV SERVER_ADDRESS=0.0.0.0 \
    SERVER_PORT=8080 \
    JAVA_OPTS="-XX:MaxRAMPercentage=75"

EXPOSE 8080

# Spring Boot actuator health endpoint (added by spring-boot-starter-actuator)
HEALTHCHECK --interval=20s --timeout=5s --start-period=60s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8080/actuator/health || exit 1

ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar /app/app.jar"]
