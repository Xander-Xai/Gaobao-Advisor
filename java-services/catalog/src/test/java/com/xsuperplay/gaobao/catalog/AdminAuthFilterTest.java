package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import tools.jackson.databind.ObjectMapper;

class AdminAuthFilterTest {
    private static final String TOKENS = """
            {"op-token":{"actor":"olga","role":"operator"},
             "rev-token":{"actor":"rita","role":"reviewer"},
             "pub-token":{"actor":"paul","role":"publisher"},
             "view-token":{"actor":"vic","role":"viewer"}}
            """;

    private AdmissionImportService service;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        var mapper = new ObjectMapper();
        var registry = new AdminTokenRegistry(TOKENS, mapper);
        service = mock(AdmissionImportService.class);
        when(service.list(anyInt())).thenReturn(List.of());
        var controller = new AdmissionImportController(service);
        mvc = MockMvcBuilders.standaloneSetup(controller)
                .addFilter(new AdminAuthFilter(registry, mapper))
                .setControllerAdvice(new ApiExceptionHandler())
                .build();
    }

    @Test
    void missingTokenIsUnauthenticated() throws Exception {
        mvc.perform(post("/api/v1/admin/admissions/import-batches")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"records\":[]}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @Test
    void invalidTokenIsUnauthenticated() throws Exception {
        mvc.perform(get("/api/v1/admin/admissions/import-batches")
                        .header("Authorization", "Bearer nope"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @Test
    void wrongRoleIsForbidden() throws Exception {
        // viewer cannot create
        mvc.perform(post("/api/v1/admin/admissions/import-batches")
                        .header("Authorization", "Bearer view-token")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"records\":[]}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        // operator cannot approve
        mvc.perform(post("/api/v1/admin/admissions/import-batches/1/approve")
                        .header("Authorization", "Bearer op-token"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        // publisher cannot reject
        mvc.perform(post("/api/v1/admin/admissions/import-batches/1/reject")
                        .header("Authorization", "Bearer pub-token"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void viewerCanReadBatches() throws Exception {
        mvc.perform(get("/api/v1/admin/admissions/import-batches")
                        .header("X-Admin-Token", "view-token"))
                .andExpect(status().isOk());
    }

    @Test
    void routeToRoleMappingIsExplicit() {
        assertEquals("operator", AdminAuthFilter.requiredRole("POST", "/api/v1/admin/admissions/import-batches"));
        assertEquals("operator",
                AdminAuthFilter.requiredRole("POST", "/api/v1/admin/admissions/import-batches/9/validate"));
        assertEquals("reviewer",
                AdminAuthFilter.requiredRole("POST", "/api/v1/admin/admissions/import-batches/9/approve"));
        assertEquals("reviewer",
                AdminAuthFilter.requiredRole("POST", "/api/v1/admin/admissions/import-batches/9/reject"));
        assertEquals("publisher",
                AdminAuthFilter.requiredRole("POST", "/api/v1/admin/admissions/import-batches/9/publish"));
        assertEquals(null, AdminAuthFilter.requiredRole("GET", "/api/v1/admin/admissions/import-batches"));
    }

    @Test
    void routeToRoleMappingNormalizesMatrixParamsEncodedSuffixesAndTrailingSlashes() {
        String base = "/api/v1/admin/admissions/import-batches/9";
        assertEquals("publisher", AdminAuthFilter.requiredRole("POST", base + "/publish;x=y"));
        assertEquals("publisher", AdminAuthFilter.requiredRole("POST", base + "/%70ublish"));
        assertEquals("publisher", AdminAuthFilter.requiredRole("POST", base + "/publish/"));
        assertEquals("publisher", AdminAuthFilter.requiredRole("POST", base + "/publish;x=y/"));
        assertEquals("reviewer", AdminAuthFilter.requiredRole("POST", base + "/approve;x=y"));
        assertEquals("reviewer", AdminAuthFilter.requiredRole("POST", base + "/reject;x=y/"));
        assertEquals("operator", AdminAuthFilter.requiredRole("POST", base + "/validate;x=y"));
        assertEquals("operator", AdminAuthFilter.requiredRole("POST", base));
    }

    @Test
    void operatorCannotPublishThroughMatrixParameterOrEncodedSuffix() throws Exception {
        mvc.perform(post("/api/v1/admin/admissions/import-batches/9/publish;x=y")
                        .header("Authorization", "Bearer op-token"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(post("/api/v1/admin/admissions/import-batches/9/%70ublish")
                        .header("Authorization", "Bearer op-token"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mvc.perform(post("/api/v1/admin/admissions/import-batches/9/approve;a=b")
                        .header("Authorization", "Bearer op-token"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void publisherCanPublishNormalAndMatrixParameterPaths() throws Exception {
        mvc.perform(post("/api/v1/admin/admissions/import-batches/9/publish")
                        .header("Authorization", "Bearer pub-token"))
                .andExpect(status().isOk());
        mvc.perform(post("/api/v1/admin/admissions/import-batches/9/publish;x=y")
                        .header("Authorization", "Bearer pub-token"))
                .andExpect(status().isOk());
    }
}
