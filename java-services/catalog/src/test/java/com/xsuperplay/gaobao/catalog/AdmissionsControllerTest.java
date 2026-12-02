package com.xsuperplay.gaobao.catalog;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

class AdmissionsControllerTest {
    private AdmissionsService service;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        service = mock(AdmissionsService.class);
        when(service.search(any())).thenReturn(new AdmissionPage(
                List.of(new AdmissionRecord(
                        1, 1, "星河大学（合成）", 10L, "计算机科学与技术",
                        "示例省", 2025, "本科一批", null, "物理",
                        650, 660.5, 670, 1000, 5, "仅用于演示", true)),
                1, 1, null, false,
                AdmissionQuery.of("示例省", 2025, "物理", null, null, null, null, null, null, null, 20, null)));
        when(service.meta()).thenReturn(new CatalogMeta(
                "SYNTHETIC_DEMO", "v1", true, "demo", "2026-12-02T00:00:00Z",
                List.of(2025), List.of("示例省"), List.of("物理")));
        when(service.majors(any(), any(), anyInt(), any())).thenReturn(
                new MajorPage(List.of(new MajorSummary(10, "计算机科学与技术", "工学", "计算机类", "本科", true)),
                        1, 1, null, false));
        when(service.rankComparison(any())).thenReturn(new RankComparisonPage(
                List.of(new AdmissionRecord(
                        1, 1, "星河大学（合成）", 10L, "计算机科学与技术",
                        "示例省", 2025, "本科一批", null, "物理",
                        650, 660.5, 670, 1000, 5, "仅用于演示", true)),
                1, 1, null, false,
                RankComparisonQuery.of("示例省", "物理", "本科一批", 2024, 2025, null, 20, null),
                0, "DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH"));
        var controller = new AdmissionsController(service);
        mvc = MockMvcBuilders.standaloneSetup(controller)
                .setControllerAdvice(new ApiExceptionHandler())
                .build();
    }

    @Test
    void admissionsEndpointReturnsBoundedPage() throws Exception {
        mvc.perform(get("/api/v1/catalog/admissions")
                        .param("province", "示例省")
                        .param("year", "2025")
                        .param("subject_type", "物理"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.count").value(1))
                .andExpect(jsonPath("$.hasMore").value(false))
                .andExpect(jsonPath("$.items[0].schoolName").value("星河大学（合成）"));
    }

    @Test
    void missingScopeIsRejectedBeforeTheDatabase() throws Exception {
        mvc.perform(get("/api/v1/catalog/admissions"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("SCOPE_REQUIRED"));
    }

    @Test
    void malformedParametersReturnStableCodes() throws Exception {
        mvc.perform(get("/api/v1/catalog/admissions").param("province", "示例省").param("limit", "500"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_LIMIT"));
        mvc.perform(get("/api/v1/catalog/admissions").param("province", "示例省").param("limit", "0"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_LIMIT"));
        mvc.perform(get("/api/v1/catalog/admissions").param("province", "示例省").param("cursor", "abc"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_CURSOR"));
        mvc.perform(get("/api/v1/catalog/admissions").param("province", "示例省").param("year", "1800"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_YEAR"));
    }

    @Test
    void schoolHistoryAndMetaAreReadOnlyEndpoints() throws Exception {
        mvc.perform(get("/api/v1/catalog/schools/1/admissions"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[0].schoolName").value("星河大学（合成）"));
        mvc.perform(get("/api/v1/catalog/meta"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.datasetVersion").value("v1"))
                .andExpect(jsonPath("$.synthetic").value(true));
    }

    @Test
    void rankComparisonEndpointIsBoundedAndReadOnly() throws Exception {
        mvc.perform(get("/api/v1/catalog/rank-comparison")
                        .param("province", "示例省")
                        .param("subject_type", "物理")
                        .param("batch", "本科一批")
                        .param("from_year", "2024")
                        .param("to_year", "2025"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.comparability").value("DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH"))
                .andExpect(jsonPath("$.missingRankCount").value(0))
                .andExpect(jsonPath("$.items[0].minRank").value(1000));

        mvc.perform(get("/api/v1/catalog/rank-comparison")
                        .param("province", "示例省")
                        .param("subject_type", "物理")
                        .param("batch", "本科一批")
                        .param("from_year", "2015")
                        .param("to_year", "2025"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_SPAN"));
    }

    @Test
    void existingResponseStatusExceptionsKeepTheirStatus() {
        var response = new ApiExceptionHandler().handleResponseStatus(
                new ResponseStatusException(HttpStatus.BAD_REQUEST, "limit must be between 1 and 200"));
        org.junit.jupiter.api.Assertions.assertEquals(400, response.getStatusCode().value());
        org.junit.jupiter.api.Assertions.assertEquals("INVALID_REQUEST", response.getBody().code());
    }

    @Test
    void unexpectedFailureDoesNotLeakInternals() throws Exception {
        when(service.meta()).thenThrow(new IllegalStateException("jdbc: secret connection string"));
        mvc.perform(get("/api/v1/catalog/meta"))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.code").value("INTERNAL_ERROR"))
                .andExpect(jsonPath("$.message").value("The catalog service could not complete the request"));
    }
}
