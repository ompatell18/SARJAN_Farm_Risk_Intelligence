package com.kshetrapal.coreapi.support;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicReference;

/**
 * In-process stand-in for the Python engine, built on the JDK HTTP server. Each test sets the response
 * (status, body, optional delay); received request bodies are recorded for assertions.
 */
public final class StubEngine implements AutoCloseable {

    public record Reply(int status, String body, long delayMs) {
    }

    private final HttpServer server;
    private final AtomicReference<Reply> reply = new AtomicReference<>(new Reply(500, "{}", 0));
    private final List<String> requests = new CopyOnWriteArrayList<>();
    public static final String MODEL_INFO = """
            {"model_name":"kshetrapal-farm-risk","model_version":"3.0.0-xgboost-f101f302","model_type":"classifier",
             "algorithm":"xgboost","feature_count":2,"feature_names":["ndvi_mean","loan_to_sof_ratio"],
             "synthetic_data_warning":"Trained on synthetic data only."}""";
    private final AtomicReference<String> modelInfo = new AtomicReference<>(MODEL_INFO);

    public StubEngine() {
        try {
            server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        server.setExecutor(Executors.newCachedThreadPool());
        server.createContext("/api/v1/assessment/farm", exchange -> {
            requests.add(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            Reply r = reply.get();
            if (r.delayMs() > 0) {
                try {
                    Thread.sleep(r.delayMs());
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }
            byte[] bytes = r.body().getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            try {
                exchange.sendResponseHeaders(r.status(), bytes.length);
                try (OutputStream os = exchange.getResponseBody()) {
                    os.write(bytes);
                }
            } catch (IOException ignored) {
                // client gave up (timeout tests)
            }
        });
        server.createContext("/api/v1/model/info", exchange -> {
            byte[] bytes = modelInfo.get().getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, bytes.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(bytes);
            }
        });
        server.start();
    }

    public String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    public void respond(int status, String body) {
        respond(status, body, 0);
    }

    public void respond(int status, String body, long delayMs) {
        reply.set(new Reply(status, body, delayMs));
    }

    public List<String> requests() {
        return requests;
    }

    public void reset() {
        requests.clear();
        reply.set(new Reply(500, "{}", 0));
    }

    @Override
    public void close() {
        server.stop(0);
    }
}
