package com.sarjan.coreapi.support;

import com.sarjan.coreapi.audit.AuditService;
import com.sarjan.coreapi.security.AccessDeniedRecorder;
import com.sarjan.coreapi.security.JwtActorProvider;
import com.sarjan.coreapi.security.ProblemAccessDeniedHandler;
import com.sarjan.coreapi.security.ProblemAuthenticationEntryPoint;
import com.sarjan.coreapi.security.SecurityConfig;
import com.sarjan.coreapi.security.SecurityProblemWriter;
import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

/**
 * For {@code @WebMvcTest} slices: the application's real security configuration (filter chain, JWT decoder,
 * role converter, 401/403 handlers, method security) with the audit writer mocked.
 */
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
@ActiveProfiles("test")
@Import({SecurityConfig.class, ProblemAuthenticationEntryPoint.class, ProblemAccessDeniedHandler.class,
        SecurityProblemWriter.class, AccessDeniedRecorder.class, JwtActorProvider.class})
@MockitoBean(types = AuditService.class)
public @interface SecuredSlice {
}
