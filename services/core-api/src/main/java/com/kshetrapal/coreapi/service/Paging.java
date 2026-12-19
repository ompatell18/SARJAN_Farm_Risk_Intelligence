package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.config.ApiProperties;
import com.kshetrapal.coreapi.exception.ApiException;
import java.time.Instant;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;

/** Shared validation for paginated, time-filtered list endpoints (same rules as the assessment list). */
final class Paging {

    private Paging() {
    }

    static PageRequest of(ApiProperties props, int page, Integer size, Sort sort) {
        int pageSize = size == null ? props.defaultPageSize() : size;
        if (page < 0) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_PAGINATION", "page must be 0 or greater");
        }
        if (pageSize < 1 || pageSize > props.maxPageSize()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_PAGINATION",
                    "size must be between 1 and " + props.maxPageSize());
        }
        return PageRequest.of(page, pageSize, sort);
    }

    static void checkRange(Instant from, Instant to) {
        if (from != null && to != null && !from.isBefore(to)) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_FILTER", "from must be before to");
        }
    }
}
