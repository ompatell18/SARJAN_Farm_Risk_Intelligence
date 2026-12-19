package com.kshetrapal.coreapi.config;

import java.net.http.HttpClient;
import java.time.Clock;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

/**
 * Application wiring. Configuration properties are enabled here (not on the main class) so that
 * test slices such as {@code @WebMvcTest} do not need engine or database settings.
 */
@Configuration
@EnableConfigurationProperties({AssessmentEngineProperties.class, ApiProperties.class, GeometryProperties.class})
public class AppConfig {

    @Bean
    Clock clock() {
        return Clock.systemUTC();
    }

    /** HTTP client for the Python engine with explicit connect and read timeouts. */
    @Bean
    public RestClient assessmentEngineRestClient(RestClient.Builder builder, AssessmentEngineProperties props) {
        HttpClient http = HttpClient.newBuilder()
                .connectTimeout(props.connectTimeout())
                .followRedirects(HttpClient.Redirect.NEVER)
                .version(HttpClient.Version.HTTP_1_1)   // no h2c upgrade attempts against uvicorn
                .build();
        JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(http);
        factory.setReadTimeout(props.readTimeout());
        return builder.baseUrl(props.baseUrl().toString()).requestFactory(factory).build();
    }
}
