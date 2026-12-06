package com.xsuperplay.gaobao.catalog;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.ResponseStatus;

/**
 * Admin write API for the admissions-import closed loop.
 *
 * Authentication and role checks are enforced by {@link AdminAuthFilter} before
 * the request reaches this controller. No endpoint accepts a target state from
 * the client; the request path selects the only legal transition.
 */
@RestController
@RequestMapping("/api/v1/admin/admissions/import-batches")
public class AdmissionImportController {
    private final AdmissionImportService service;

    public AdmissionImportController(AdmissionImportService service) {
        this.service = service;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ImportBatchDetail create(
            @RequestBody CreateImportBatchRequest request,
            @RequestHeader(name = "Idempotency-Key", required = false) String idempotencyKey,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId,
            @RequestAttribute(AdminAuthFilter.PRINCIPAL_ATTRIBUTE) AdminPrincipal principal) {
        return service.create(request, idempotencyKey, principal, requestId);
    }

    @GetMapping
    public List<ImportBatchView> list(@RequestParam(defaultValue = "50") int limit) {
        return service.list(limit);
    }

    @GetMapping("/{id}")
    public ImportBatchDetail get(@PathVariable long id) {
        return service.get(id);
    }

    @PostMapping("/{id}/validate")
    public ImportBatchDetail validate(
            @PathVariable long id,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId,
            @RequestAttribute(AdminAuthFilter.PRINCIPAL_ATTRIBUTE) AdminPrincipal principal) {
        return service.validate(id, principal, requestId);
    }

    @PostMapping("/{id}/approve")
    public ImportBatchDetail approve(
            @PathVariable long id,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId,
            @RequestAttribute(AdminAuthFilter.PRINCIPAL_ATTRIBUTE) AdminPrincipal principal) {
        return service.approve(id, principal, requestId);
    }

    @PostMapping("/{id}/reject")
    public ImportBatchDetail reject(
            @PathVariable long id,
            @RequestBody(required = false) RejectImportRequest body,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId,
            @RequestAttribute(AdminAuthFilter.PRINCIPAL_ATTRIBUTE) AdminPrincipal principal) {
        return service.reject(id, body == null ? null : body.reason(), principal, requestId);
    }

    @PostMapping("/{id}/publish")
    public ResponseEntity<PublishOutcome> publish(
            @PathVariable long id,
            @RequestHeader(name = "X-Request-Id", required = false) String requestId,
            @RequestAttribute(AdminAuthFilter.PRINCIPAL_ATTRIBUTE) AdminPrincipal principal) {
        return ResponseEntity.ok(service.publish(id, principal, requestId));
    }
}
