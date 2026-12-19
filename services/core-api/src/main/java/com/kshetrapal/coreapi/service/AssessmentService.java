package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.audit.AuditOutcome;
import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.client.AssessmentEngineClient;
import com.kshetrapal.coreapi.client.EngineAssessment;
import com.kshetrapal.coreapi.client.EngineAssessmentRequest;
import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.config.ApiProperties;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest;
import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.dto.AssessmentSummary;
import com.kshetrapal.coreapi.dto.CreateAssessmentRequest;
import com.kshetrapal.coreapi.dto.LoanTermsRequest;
import com.kshetrapal.coreapi.dto.PageResponse;
import com.kshetrapal.coreapi.entity.ApplicationStatus;
import com.kshetrapal.coreapi.entity.Assessment;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.entity.LoanApplication;
import com.kshetrapal.coreapi.entity.OfficerDecision;
import com.kshetrapal.coreapi.entity.Parcel;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.repository.AssessmentRepository;
import com.kshetrapal.coreapi.repository.LoanApplicationRepository;
import com.kshetrapal.coreapi.repository.OfficerDecisionRepository;
import com.kshetrapal.coreapi.repository.ParcelRepository;
import jakarta.persistence.criteria.Predicate;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import org.locationtech.jts.io.WKTWriter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.ObjectMapper;

/**
 * Creates assessments by calling the Python engine and stores the result.
 *
 * <p>Consistency model (no distributed transaction): the engine is called <b>outside</b> any database
 * transaction. Only after a valid engine response is received are the loan application, the assessment
 * and its audit event written together in one local transaction. If the engine fails, nothing but an
 * {@code ASSESSMENT_ENGINE_FAILURE} audit event is written; if the database write fails after a successful
 * engine call, the engine result is simply lost (the engine is stateless for the backend: it is called
 * with {@code store_result=false}) and the client may retry.
 */
@Service
public class AssessmentService {

    public static final Pattern IDEMPOTENCY_KEY = Pattern.compile("^[A-Za-z0-9._:\\-]{8,128}$");
    private static final Logger log = LoggerFactory.getLogger(AssessmentService.class);

    private final ParcelRepository parcels;
    private final LoanApplicationRepository applications;
    private final AssessmentRepository assessments;
    private final OfficerDecisionRepository decisions;
    private final AssessmentEngineClient engine;
    private final AuditService audit;
    private final AssessmentMapper assessmentMapper;
    private final ObjectMapper json;
    private final TransactionTemplate tx;
    private final ApiProperties apiProps;

    public AssessmentService(ParcelRepository parcels, LoanApplicationRepository applications,
                             AssessmentRepository assessments, OfficerDecisionRepository decisions,
                             AssessmentEngineClient engine, AuditService audit, AssessmentMapper assessmentMapper,
                             ObjectMapper json, TransactionTemplate tx, ApiProperties apiProps) {
        this.parcels = parcels;
        this.applications = applications;
        this.assessments = assessments;
        this.decisions = decisions;
        this.engine = engine;
        this.audit = audit;
        this.assessmentMapper = assessmentMapper;
        this.json = json;
        this.tx = tx;
        this.apiProps = apiProps;
    }

    /** Result of a create call: {@code created} is false when an idempotent replay returned a stored record. */
    public record CreateResult(AssessmentResponse assessment, boolean created) {
    }

    private record Prepared(Parcel parcel, LoanApplication existingApplication, EngineAssessmentRequest.LoanTerms terms) {
    }

    public CreateResult create(CreateAssessmentRequest request, String idempotencyKey) {
        String fingerprint = null;
        if (idempotencyKey != null) {
            if (!IDEMPOTENCY_KEY.matcher(idempotencyKey).matches()) {
                throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_IDEMPOTENCY_KEY",
                        "Idempotency-Key must be 8-128 characters of letters, digits and . _ : -");
            }
            fingerprint = LogSafe.sha256(json.writeValueAsString(request));
            CreateResult replay = replay(idempotencyKey, fingerprint);
            if (replay != null) {
                return replay;
            }
        }

        Prepared prepared = tx.execute(status -> prepare(request));
        Parcel parcel = prepared.parcel();
        String engineDataMode = request.dataMode() == null ? null : request.dataMode().toLowerCase(java.util.Locale.ROOT);
        EngineAssessmentRequest engineRequest = new EngineAssessmentRequest(parcel.getParcelId(),
                new WKTWriter(2).write(parcel.getBoundary()), 4326, parcel.getRecordedAreaHa(), parcel.getSoilType(),
                prepared.terms(), Boolean.FALSE, engineDataMode, toEngineIndicators(request.agriculturalIndicators()));

        EngineAssessment result;
        try {
            result = engine.assess(engineRequest);   // outside any DB transaction
        } catch (EngineException e) {
            recordEngineFailure(parcel, e);
            throw toApiException(e);
        }

        String key = idempotencyKey;
        String fp = fingerprint;
        try {
            AssessmentResponse saved = tx.execute(status ->
                    assessmentMapper.toResponse(persist(prepared, request.loanTerms(), result, key, fp), null));
            log.info("assessment stored assessmentId={} parcelRef={} status={}", saved.assessmentId(),
                    LogSafe.ref(parcel.getParcelId()), saved.status());
            return new CreateResult(saved, true);
        } catch (DataIntegrityViolationException e) {
            if (key != null) {   // lost a race with a concurrent request using the same key
                CreateResult replay = replay(key, fp);
                if (replay != null) {
                    return replay;
                }
            }
            throw e;
        }
    }

    private static EngineAssessmentRequest.EngineAgriculturalIndicators toEngineIndicators(
            AgriculturalIndicatorsRequest src) {
        if (src == null) {
            return null;
        }
        EngineAssessmentRequest.Vegetation veg = src.vegetation() == null ? null
                : new EngineAssessmentRequest.Vegetation(
                        src.vegetation().ndviSeasons() == null ? null
                                : src.vegetation().ndviSeasons().stream()
                                        .map(s -> new EngineAssessmentRequest.NdviSeason(
                                                s.seasonId(), s.ndviMean(), s.ndviMin(), s.ndviMax(), s.ndviStd(),
                                                s.validObservations(), s.imputed(), s.observationDate(), s.dataSource()))
                                        .toList(),
                        src.vegetation().cropSeasons() == null ? null
                                : src.vegetation().cropSeasons().stream()
                                        .map(c -> new EngineAssessmentRequest.CropSeason(
                                                c.seasonId(), c.cropType(), c.vigourIndex(),
                                                c.observationDate(), c.dataSource()))
                                        .toList(),
                        src.vegetation().ndviUnit(),
                        src.vegetation().observationDate(),
                        src.vegetation().dataSource());
        EngineAssessmentRequest.Weather weather = src.weather() == null ? null
                : new EngineAssessmentRequest.Weather(
                        src.weather().weatherSeasons() == null ? null
                                : src.weather().weatherSeasons().stream()
                                        .map(w -> new EngineAssessmentRequest.WeatherSeason(
                                                w.seasonId(), w.rainfallMm(), w.rainfallNormalMm(),
                                                w.rainfallDeviationPct(), w.tmaxMeanC(), w.tmaxAnomalyC(),
                                                w.heatStressDays(), w.dailyTmaxC(), w.droughtIndex(),
                                                w.droughtSeverityLevel(), w.rainfallImputed(),
                                                w.rainfallUnit(), w.temperatureUnit(),
                                                w.observationDate(), w.dataSource()))
                                        .toList(),
                        src.weather().rainfallUnit(),
                        src.weather().temperatureUnit(),
                        src.weather().observationDate(),
                        src.weather().dataSource());
        EngineAssessmentRequest.DroughtWater dw = src.droughtWater() == null ? null
                : new EngineAssessmentRequest.DroughtWater(
                        src.droughtWater().waterAvailabilityIndex(),
                        src.droughtWater().seasonalWaterAvailability(),
                        src.droughtWater().seasonalWaterStress(),
                        src.droughtWater().observationDate(),
                        src.droughtWater().dataSource());
        EngineAssessmentRequest.Irrigation irr = src.irrigation() == null ? null
                : new EngineAssessmentRequest.Irrigation(
                        src.irrigation().irrigationAvailable(),
                        src.irrigation().irrigationType(),
                        src.irrigation().irrigationReliability(),
                        src.irrigation().irrigatedAreaFraction(),
                        src.irrigation().waterAvailabilityIndex(),
                        src.irrigation().seasonalWaterAvailability(),
                        src.irrigation().seasonalWaterStress(),
                        src.irrigation().irrigationSource(),
                        src.irrigation().observationDate(),
                        src.irrigation().dataSource());
        EngineAssessmentRequest.Market mkt = src.market() == null ? null
                : new EngineAssessmentRequest.Market(
                        src.market().distanceToMarketKm(),
                        src.market().distanceToPavedRoadKm(),
                        src.market().roadType(),
                        src.market().roadAccessIndex(),
                        src.market().marketAccessIndex(),
                        src.market().distanceToMarketMethod(),
                        src.market().marketAvailable(),
                        src.market().distanceUnit(),
                        src.market().observationDate(),
                        src.market().dataSource());
        return new EngineAssessmentRequest.EngineAgriculturalIndicators(
                src.schemaVersion(), src.dataSource(), src.observationTimestamp(), veg, weather, dw, irr, mkt);
    }

    private CreateResult replay(String key, String fingerprint) {
        return tx.execute(status -> assessments.findByIdempotencyKey(key).map(existing -> {
            if (!fingerprint.equals(existing.getRequestFingerprint())) {
                throw ApiException.conflict("IDEMPOTENCY_KEY_REUSED",
                        "This Idempotency-Key was already used for a different request");
            }
            return new CreateResult(assessmentMapper.toResponse(existing,
                    decisions.findByAssessment_Id(existing.getId()).orElse(null)), false);
        }).orElse(null));
    }

    private Prepared prepare(CreateAssessmentRequest request) {
        Parcel parcel = parcels.findByParcelId(request.parcelId())
                .orElseThrow(() -> ApiException.notFound("PARCEL_NOT_FOUND", "Parcel not found; register it first"));
        if (request.applicationId() == null) {
            LoanTermsRequest t = request.loanTerms();
            return new Prepared(parcel, null, new EngineAssessmentRequest.LoanTerms(t.loanAmountInr(),
                    t.loanToSofRatio(), t.scaleOfFinanceInrHa(), t.financedCrop(), t.seasonOrDefault()));
        }
        LoanApplication app = applications.findByApplicationId(request.applicationId())
                .orElseThrow(() -> ApiException.notFound("APPLICATION_NOT_FOUND", "Loan application not found"));
        if (!app.getParcel().getId().equals(parcel.getId())) {
            throw ApiException.conflict("APPLICATION_PARCEL_MISMATCH", "The loan application belongs to a different parcel");
        }
        if (app.getStatus() == ApplicationStatus.DECISION_RECORDED) {
            throw ApiException.conflict("DECISION_ALREADY_RECORDED",
                    "An officer decision is already recorded for this application; it cannot be re-assessed");
        }
        return new Prepared(parcel, app, new EngineAssessmentRequest.LoanTerms(app.getLoanAmountInr(),
                app.getLoanToSofRatio(), app.getScaleOfFinanceInrHa(), app.getFinancedCrop(), app.getFinancedSeason()));
    }

    private Assessment persist(Prepared prepared, LoanTermsRequest newTerms, EngineAssessment result,
                               String key, String fingerprint) {
        Parcel parcel = parcels.findById(prepared.parcel().getId()).orElseThrow();
        LoanApplication app;
        if (prepared.existingApplication() != null) {
            app = applications.findById(prepared.existingApplication().getId()).orElseThrow();
            if (app.getStatus() == ApplicationStatus.DECISION_RECORDED) {   // decided while the engine was running
                throw ApiException.conflict("DECISION_ALREADY_RECORDED",
                        "An officer decision was recorded for this application during the assessment");
            }
        } else {
            app = new LoanApplication(parcel, newTerms.loanAmountInr(), newTerms.scaleOfFinanceInrHa(),
                    newTerms.loanToSofRatio(), newTerms.financedCrop(), newTerms.seasonOrDefault());
        }
        app.setStatus(ApplicationStatus.forAssessment(result.status()));
        applications.save(app);

        EngineAssessment.Risk risk = result.risk();
        Assessment a = new Assessment(parcel, app, result.status(), result.errorCode(),
                risk == null ? null : risk.probability(), risk == null ? null : risk.score(),
                risk == null ? null : risk.band(), risk == null ? null : risk.modelVersion(),
                result.usesSyntheticData(), result.engineAssessmentId(), result.rawJson());
        if (key != null) {
            a.setIdempotency(key, fingerprint);
        }
        assessments.saveAndFlush(a);

        Map<String, Object> details = new LinkedHashMap<>();
        details.put("parcelId", prepared.parcel().getParcelId());
        details.put("applicationId", app.getApplicationId().toString());
        details.put("status", result.status().name());
        details.put("errorCode", result.errorCode());
        details.put("riskBand", risk == null ? null : risk.band());
        details.put("modelVersion", risk == null ? null : risk.modelVersion());
        details.put("engineAssessmentId", result.engineAssessmentId());
        details.put("reassessment", prepared.existingApplication() != null);
        audit.record(AuditEventType.ASSESSMENT_CREATED, "ASSESSMENT", a.getAssessmentId().toString(),
                AuditOutcome.SUCCESS, details);
        return a;
    }

    private void recordEngineFailure(Parcel parcel, EngineException e) {
        try {
            Map<String, Object> details = new LinkedHashMap<>();
            details.put("parcelId", parcel.getParcelId());
            details.put("failure", e.kind().name());
            audit.recordStandalone(AuditEventType.ASSESSMENT_ENGINE_FAILURE, "PARCEL", parcel.getParcelId(),
                    AuditOutcome.FAILURE, details);
        } catch (RuntimeException auditError) {   // never hide the engine failure behind an audit failure
            log.error("could not record engine failure audit event: {}", auditError.getClass().getSimpleName());
        }
    }

    public static ApiException toApiException(EngineException e) {
        return switch (e.kind()) {
            case UNAVAILABLE -> new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "ENGINE_UNAVAILABLE",
                    "The assessment engine is unavailable. No assessment was created; retry later.");
            case TIMEOUT -> new ApiException(HttpStatus.GATEWAY_TIMEOUT, "ENGINE_TIMEOUT",
                    "The assessment engine did not respond in time. No assessment was created; retry later.");
            case ENGINE_ERROR -> new ApiException(HttpStatus.BAD_GATEWAY, "ENGINE_ERROR",
                    "The assessment engine reported an internal error. No assessment was created.");
            case INVALID_RESPONSE -> new ApiException(HttpStatus.BAD_GATEWAY, "ENGINE_INVALID_RESPONSE",
                    "The assessment engine returned an unusable response. No assessment was created.");
            case REJECTED_REQUEST -> new ApiException(HttpStatus.UNPROCESSABLE_CONTENT, "ENGINE_REJECTED_REQUEST",
                    "The assessment engine rejected the request. No assessment was created.", e.publicDetails());
        };
    }

    @Transactional(readOnly = true)
    public AssessmentResponse get(UUID assessmentId) {
        Assessment a = assessments.findByAssessmentId(assessmentId)
                .orElseThrow(() -> ApiException.notFound("ASSESSMENT_NOT_FOUND", "Assessment not found"));
        return assessmentMapper.toResponse(a, decisions.findByAssessment_Id(a.getId()).orElse(null));
    }

    @Transactional(readOnly = true)
    public PageResponse<AssessmentSummary> list(AssessmentFilter filter, int page, Integer size) {
        int pageSize = size == null ? apiProps.defaultPageSize() : size;
        if (page < 0) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_PAGINATION", "page must be 0 or greater");
        }
        if (pageSize < 1 || pageSize > apiProps.maxPageSize()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_PAGINATION",
                    "size must be between 1 and " + apiProps.maxPageSize());
        }
        if (filter.from() != null && filter.to() != null && !filter.from().isBefore(filter.to())) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_FILTER", "from must be before to");
        }
        PageRequest pageable = PageRequest.of(page, pageSize,
                Sort.by(Sort.Order.desc("createdAt"), Sort.Order.desc("id")));
        Page<Assessment> result = assessments.findAll(specification(filter), pageable);
        List<Long> ids = result.getContent().stream().map(Assessment::getId).toList();
        Set<Long> decided = ids.isEmpty() ? Set.of() : new HashSet<>(decisions.findAssessmentIdsWithDecision(ids));
        return PageResponse.of(result, result.getContent().stream()
                .map(a -> assessmentMapper.toSummary(a, decided.contains(a.getId()))).toList());
    }

    static Specification<Assessment> specification(AssessmentFilter f) {
        return (root, query, cb) -> {
            List<Predicate> p = new ArrayList<>();
            if (f.parcelId() != null) {
                p.add(cb.equal(root.get("parcel").get("parcelId"), f.parcelId()));
            }
            if (!f.statuses().isEmpty()) {
                p.add(root.get("status").in(f.statuses()));
            }
            if (f.hasDecision() != null) {
                var sub = query.subquery(Long.class);
                var d = sub.from(OfficerDecision.class);
                sub.select(d.get("id")).where(cb.equal(d.get("assessment"), root));
                p.add(f.hasDecision() ? cb.exists(sub) : cb.not(cb.exists(sub)));
            }
            if (f.riskBand() != null) {
                p.add(cb.equal(root.get("riskBand"), f.riskBand()));
            }
            if (f.modelVersion() != null) {
                p.add(cb.equal(root.get("modelVersion"), f.modelVersion()));
            }
            if (f.applicationId() != null) {
                p.add(cb.equal(root.get("loanApplication").get("applicationId"), f.applicationId()));
            }
            if (f.from() != null) {
                p.add(cb.greaterThanOrEqualTo(root.get("createdAt"), f.from()));
            }
            if (f.to() != null) {
                p.add(cb.lessThan(root.get("createdAt"), f.to()));
            }
            return cb.and(p.toArray(Predicate[]::new));
        };
    }
}
