package com.kshetrapal.coreapi.repository;

import com.kshetrapal.coreapi.entity.AuditEvent;
import com.kshetrapal.coreapi.entity.AuditEventType;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;

/** Read and insert only: the table is append-only (database triggers reject UPDATE, DELETE and TRUNCATE). */
public interface AuditEventRepository extends JpaRepository<AuditEvent, Long>, JpaSpecificationExecutor<AuditEvent> {

    List<AuditEvent> findByEntityTypeAndEntityIdOrderByOccurredAtAsc(String entityType, String entityId);

    long countByEventType(AuditEventType eventType);
}
