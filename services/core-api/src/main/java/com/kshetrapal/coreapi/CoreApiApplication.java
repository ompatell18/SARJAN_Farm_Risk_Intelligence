package com.kshetrapal.coreapi;

import java.util.TimeZone;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * Kshetrapal Core API: business backend for parcels, loan applications, assessments and officer
 * decisions. Agricultural indicators, model predictions and SHAP explanations are produced by the
 * Python assessment engine and consumed over HTTP; none of that logic lives here.
 */
@SpringBootApplication
public class CoreApiApplication {

    static {
        // All timestamps are UTC. Pinning the JVM zone also stops the JDBC driver from sending a legacy
        // zone alias (e.g. "Asia/Calcutta") that PostgreSQL 18 images may reject at connection time.
        TimeZone.setDefault(TimeZone.getTimeZone("UTC"));
    }

    public static void main(String[] args) {
        SpringApplication.run(CoreApiApplication.class, args);
    }
}
