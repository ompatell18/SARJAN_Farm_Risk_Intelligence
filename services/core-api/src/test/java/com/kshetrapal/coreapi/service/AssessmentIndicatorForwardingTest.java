package com.kshetrapal.coreapi.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.client.AssessmentEngineClient;
import com.kshetrapal.coreapi.client.EngineAssessment;
import com.kshetrapal.coreapi.client.EngineAssessmentRequest;
import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.config.ApiProperties;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.CropSeasonRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.IrrigationRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.MarketRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.NdviSeasonRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.VegetationIndicatorsRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.WeatherIndicatorsRequest;
import com.kshetrapal.coreapi.dto.AgriculturalIndicatorsRequest.WeatherSeasonRequest;
import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.dto.CreateAssessmentRequest;
import com.kshetrapal.coreapi.dto.LoanTermsRequest;
import com.kshetrapal.coreapi.entity.Assessment;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.entity.LoanApplication;
import com.kshetrapal.coreapi.entity.Parcel;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.repository.AssessmentRepository;
import com.kshetrapal.coreapi.repository.LoanApplicationRepository;
import com.kshetrapal.coreapi.repository.OfficerDecisionRepository;
import com.kshetrapal.coreapi.repository.ParcelRepository;
import java.math.BigDecimal;
import java.util.List;
import java.util.Optional;
import java.util.function.Consumer;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.locationtech.jts.geom.GeometryFactory;
import org.locationtech.jts.geom.MultiPolygon;
import org.locationtech.jts.geom.Polygon;
import org.locationtech.jts.io.WKTReader;
import org.mockito.ArgumentCaptor;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.TransactionCallback;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.json.JsonMapper;

class AssessmentIndicatorForwardingTest {

    private ParcelRepository parcels;
    private LoanApplicationRepository applications;
    private AssessmentRepository assessments;
    private OfficerDecisionRepository decisions;
    private AssessmentEngineClient engine;
    private AuditService audit;
    private ObjectMapper mapper;
    private AssessmentService service;

    @BeforeEach
    void setUp() {
        parcels = mock(ParcelRepository.class);
        applications = mock(LoanApplicationRepository.class);
        assessments = mock(AssessmentRepository.class);
        decisions = mock(OfficerDecisionRepository.class);
        engine = mock(AssessmentEngineClient.class);
        audit = mock(AuditService.class);
        mapper = JsonMapper.builder().build();

        TransactionTemplate tx = new TransactionTemplate() {
            @Override
            public <T> T execute(TransactionCallback<T> action) {
                return action.doInTransaction(mock(TransactionStatus.class));
            }

            @Override
            public void executeWithoutResult(Consumer<TransactionStatus> action) {
                action.accept(mock(TransactionStatus.class));
            }
        };
        service = new AssessmentService(parcels, applications, assessments, decisions, engine, audit,
                new AssessmentMapper(mapper), mapper, tx, new ApiProperties(20, 100));
    }

    private Parcel sampleParcel(String parcelId) throws Exception {
        Polygon geom = (Polygon) new WKTReader().read(
                "POLYGON((75.701 30.953, 75.703 30.954, 75.702 30.955, 75.700 30.954, 75.701 30.953))");
        MultiPolygon mp = new GeometryFactory().createMultiPolygon(new Polygon[]{geom});
        mp.setSRID(4326);
        return new Parcel(parcelId, mp, mp.getCentroid(), new BigDecimal("1.50"));
    }

    private AgriculturalIndicatorsRequest sampleIndicators() {
        return new AgriculturalIndicatorsRequest(
                "1.0",
                "field_officer_survey",
                "2023-11-15T10:30:00Z",
                new VegetationIndicatorsRequest(
                        List.of(new NdviSeasonRequest("KHARIF_2021", new BigDecimal("0.45"),
                                new BigDecimal("0.20"), new BigDecimal("0.70"), new BigDecimal("0.12"),
                                8, false, "2021-10-15", "user_supplied")),
                        List.of(new CropSeasonRequest("KHARIF_2021", "WHEAT", null, null, null)),
                        "ndvi_index", "2023-11-01", "user_supplied"),
                new WeatherIndicatorsRequest(
                        List.of(new WeatherSeasonRequest("KHARIF_2021", new BigDecimal("600"),
                                new BigDecimal("650"), null, new BigDecimal("33.0"),
                                new BigDecimal("0.5"), new BigDecimal("10"), null,
                                new BigDecimal("0.4"), 0, false, "mm", "celsius", null, null)),
                        "mm", "celsius", "2023-11-01", "user_supplied"),
                null,
                new IrrigationRequest(true, "CANAL", new BigDecimal("0.8"), new BigDecimal("0.9"),
                        null, null, null, "state_canal", "2023-11-01", "user_supplied"),
                new MarketRequest(new BigDecimal("8.5"), new BigDecimal("2.0"), "PAVED_ALL_WEATHER",
                        null, null, "road_network", true, "km", "2023-11-01", "user_supplied"));
    }

    @Test
    void forwardsIndicatorsAndDataModeToPythonEngineAndPersistsCompletedResult() throws Exception {
        Parcel parcel = sampleParcel("NEW-FARM-001");
        when(parcels.findByParcelId("NEW-FARM-001")).thenReturn(Optional.of(parcel));
        when(parcels.findById(parcel.getId())).thenReturn(Optional.of(parcel));
        when(applications.save(any())).thenAnswer(inv -> inv.getArgument(0));
        when(assessments.saveAndFlush(any())).thenAnswer(inv -> inv.getArgument(0));

        String rawJson = """
                {
                  "assessment_id":"0123456789abcdef0123456789abcdef",
                  "status":"completed",
                  "data_mode":"real_supplied",
                  "prediction_available":true,
                  "available_indicator_groups":["vegetation","weather_drought","irrigation","market_access"],
                  "missing_indicator_groups":[],
                  "risk_prediction":{"predicted_high_risk_probability":0.12,"risk_score":12,"risk_band":"Low","model_version":"3.0.0-xgboost-f101f302"},
                  "disclaimers":{"decision_support":"Decision support only"}
                }
                """;
        when(engine.assess(any())).thenReturn(new EngineAssessment(
                200, "0123456789abcdef0123456789abcdef", AssessmentStatus.COMPLETED, null,
                new EngineAssessment.Risk(new BigDecimal("0.120000"), (short) 12, "Low", "3.0.0-xgboost-f101f302"),
                false, rawJson));

        CreateAssessmentRequest req = new CreateAssessmentRequest(
                "NEW-FARM-001", null,
                new LoanTermsRequest(new BigDecimal("75000"), new BigDecimal("1.0"), null, "WHEAT", "RABI_2023_24"),
                "REAL_SUPPLIED",
                sampleIndicators());

        AssessmentService.CreateResult res = service.create(req, null);
        assertThat(res.created()).isTrue();
        AssessmentResponse body = res.assessment();
        assertThat(body.status()).isEqualTo("COMPLETED");
        assertThat(body.usesSyntheticData()).isFalse();
        assertThat(body.risk()).isNotNull();
        assertThat(body.risk().band()).isEqualTo("Low");
        assertThat(body.result().path("data_mode").asString()).isEqualTo("real_supplied");
        assertThat(body.result().path("prediction_available").asBoolean()).isTrue();

        ArgumentCaptor<EngineAssessmentRequest> captor = ArgumentCaptor.forClass(EngineAssessmentRequest.class);
        verify(engine).assess(captor.capture());
        EngineAssessmentRequest sent = captor.getValue();
        assertThat(sent.dataMode()).isEqualTo("real_supplied");
        assertThat(sent.agriculturalIndicators()).isNotNull();
        assertThat(sent.agriculturalIndicators().schemaVersion()).isEqualTo("1.0");
        assertThat(sent.agriculturalIndicators().irrigation().irrigationSource()).isEqualTo("state_canal");
        assertThat(sent.agriculturalIndicators().market().distanceToMarketMethod()).isEqualTo("road_network");

        JsonNode serialized = mapper.readTree(mapper.writeValueAsString(sent));
        assertThat(serialized.path("data_mode").asString()).isEqualTo("real_supplied");
        assertThat(serialized.path("agricultural_indicators").path("vegetation").path("ndvi_seasons").get(0).path("season_id").asString())
                .isEqualTo("KHARIF_2021");
    }

    @Test
    void handlesPartiallyAvailableResponseWithoutFabricatingRisk() throws Exception {
        Parcel parcel = sampleParcel("NEW-FARM-002");
        when(parcels.findByParcelId("NEW-FARM-002")).thenReturn(Optional.of(parcel));
        when(parcels.findById(parcel.getId())).thenReturn(Optional.of(parcel));
        when(applications.save(any())).thenAnswer(inv -> inv.getArgument(0));
        when(assessments.saveAndFlush(any())).thenAnswer(inv -> inv.getArgument(0));

        String rawJson = """
                {
                  "assessment_id":"0123456789abcdef0123456789abcdef",
                  "status":"partially_available",
                  "data_mode":"real_supplied",
                  "prediction_available":false,
                  "available_indicator_groups":["vegetation"],
                  "missing_indicator_groups":["weather_drought","irrigation","market_access"],
                  "error":{"code":"INSUFFICIENT_INDICATOR_DATA","message":"Missing indicator groups"},
                  "disclaimers":{"decision_support":"Decision support only"}
                }
                """;
        when(engine.assess(any())).thenReturn(new EngineAssessment(
                200, "0123456789abcdef0123456789abcdef", AssessmentStatus.PARTIALLY_AVAILABLE,
                "INSUFFICIENT_INDICATOR_DATA", null, false, rawJson));

        CreateAssessmentRequest req = new CreateAssessmentRequest(
                "NEW-FARM-002", null,
                new LoanTermsRequest(new BigDecimal("75000"), new BigDecimal("1.0"), null, "WHEAT", "RABI_2023_24"),
                "real_supplied",
                null);

        AssessmentService.CreateResult res = service.create(req, null);
        assertThat(res.assessment().status()).isEqualTo("PARTIALLY_AVAILABLE");
        assertThat(res.assessment().risk()).isNull();
        assertThat(res.assessment().errorCode()).isEqualTo("INSUFFICIENT_INDICATOR_DATA");
        assertThat(res.assessment().result().path("missing_indicator_groups").size()).isEqualTo(3);
    }

    @Test
    void translatesPythonValidationRejectionToUnprocessableContent() throws Exception {
        Parcel parcel = sampleParcel("NEW-FARM-003");
        when(parcels.findByParcelId("NEW-FARM-003")).thenReturn(Optional.of(parcel));
        when(engine.assess(any())).thenThrow(new EngineException(
                EngineException.Kind.REJECTED_REQUEST,
                "Engine rejected the request",
                List.of("agricultural_indicators.observation_timestamp: invalid ISO-8601 date"),
                null));

        CreateAssessmentRequest req = new CreateAssessmentRequest(
                "NEW-FARM-003", null,
                new LoanTermsRequest(new BigDecimal("75000"), new BigDecimal("1.0"), null, "WHEAT", "RABI_2023_24"),
                "real_supplied",
                null);

        assertThatThrownBy(() -> service.create(req, null))
                .isInstanceOf(ApiException.class)
                .satisfies(ex -> {
                    ApiException api = (ApiException) ex;
                    assertThat(api.status()).isEqualTo(HttpStatus.UNPROCESSABLE_CONTENT);
                    assertThat(api.code()).isEqualTo("ENGINE_REJECTED_REQUEST");
                    assertThat(api.details()).anyMatch(m -> m.contains("observation_timestamp"));
                });
    }
}
