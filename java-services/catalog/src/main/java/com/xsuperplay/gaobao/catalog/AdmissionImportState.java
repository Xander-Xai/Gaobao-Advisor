package com.xsuperplay.gaobao.catalog;

import java.util.EnumMap;
import java.util.EnumSet;
import java.util.Map;
import java.util.Set;

/**
 * Explicit admission-import lifecycle. The only legal edges are declared here;
 * no HTTP payload can move a batch straight into a terminal state.
 *
 * <pre>
 *   DRAFT ──▶ VALIDATING ──▶ VALIDATED ──▶ APPROVED ──▶ PUBLISHED
 *                 │               │
 *                 ▼               ▼
 *         VALIDATION_FAILED     REJECTED
 *                 │
 *                 └──▶ VALIDATING (retry)
 * </pre>
 */
public enum AdmissionImportState {
    DRAFT,
    VALIDATING,
    VALIDATED,
    APPROVED,
    PUBLISHED,
    VALIDATION_FAILED,
    REJECTED;

    private static final Map<AdmissionImportState, Set<AdmissionImportState>> ALLOWED =
            new EnumMap<>(AdmissionImportState.class);

    static {
        ALLOWED.put(DRAFT, EnumSet.of(VALIDATING));
        ALLOWED.put(VALIDATING, EnumSet.of(VALIDATED, VALIDATION_FAILED));
        ALLOWED.put(VALIDATION_FAILED, EnumSet.of(VALIDATING));
        ALLOWED.put(VALIDATED, EnumSet.of(APPROVED, REJECTED));
        ALLOWED.put(APPROVED, EnumSet.of(PUBLISHED));
        ALLOWED.put(PUBLISHED, EnumSet.noneOf(AdmissionImportState.class));
        ALLOWED.put(REJECTED, EnumSet.noneOf(AdmissionImportState.class));
    }

    public boolean canTransitionTo(AdmissionImportState target) {
        return ALLOWED.getOrDefault(this, Set.of()).contains(target);
    }

    public boolean isTerminal() {
        return this == PUBLISHED || this == REJECTED;
    }

    public static AdmissionImportState parse(String value) {
        try {
            return AdmissionImportState.valueOf(value);
        } catch (RuntimeException exc) {
            throw CatalogException.conflict("INVALID_STATE", "Stored import state is not recognized");
        }
    }

    static void assertTransition(AdmissionImportState from, AdmissionImportState to) {
        if (!from.canTransitionTo(to)) {
            throw CatalogException.conflict(
                    "INVALID_TRANSITION", "Import batch cannot move from " + from + " to " + to);
        }
    }
}
