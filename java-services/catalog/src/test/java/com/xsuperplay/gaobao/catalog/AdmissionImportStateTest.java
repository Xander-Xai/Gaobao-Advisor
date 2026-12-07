package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class AdmissionImportStateTest {

    @Test
    void legalForwardTransitionsAreAllowed() {
        assertTrue(AdmissionImportState.DRAFT.canTransitionTo(AdmissionImportState.VALIDATING));
        assertTrue(AdmissionImportState.VALIDATING.canTransitionTo(AdmissionImportState.VALIDATED));
        assertTrue(AdmissionImportState.VALIDATING.canTransitionTo(AdmissionImportState.VALIDATION_FAILED));
        assertTrue(AdmissionImportState.VALIDATION_FAILED.canTransitionTo(AdmissionImportState.VALIDATING));
        assertTrue(AdmissionImportState.DRAFT.canTransitionTo(AdmissionImportState.REJECTED));
        assertTrue(AdmissionImportState.VALIDATION_FAILED.canTransitionTo(AdmissionImportState.REJECTED));
        assertTrue(AdmissionImportState.VALIDATED.canTransitionTo(AdmissionImportState.APPROVED));
        assertTrue(AdmissionImportState.VALIDATED.canTransitionTo(AdmissionImportState.REJECTED));
        assertTrue(AdmissionImportState.APPROVED.canTransitionTo(AdmissionImportState.PUBLISHED));
    }

    @Test
    void clientCannotJumpToTerminalStates() {
        assertFalse(AdmissionImportState.DRAFT.canTransitionTo(AdmissionImportState.PUBLISHED));
        assertFalse(AdmissionImportState.DRAFT.canTransitionTo(AdmissionImportState.APPROVED));
        assertFalse(AdmissionImportState.VALIDATED.canTransitionTo(AdmissionImportState.PUBLISHED));
        assertFalse(AdmissionImportState.PUBLISHED.canTransitionTo(AdmissionImportState.PUBLISHED));
        assertFalse(AdmissionImportState.REJECTED.canTransitionTo(AdmissionImportState.APPROVED));
    }

    @Test
    void terminalStatesStopTheMachine() {
        assertTrue(AdmissionImportState.PUBLISHED.isTerminal());
        assertTrue(AdmissionImportState.REJECTED.isTerminal());
        assertFalse(AdmissionImportState.APPROVED.isTerminal());
        assertEquals(0, AdmissionImportState.PUBLISHED.canTransitionTo(AdmissionImportState.VALIDATED) ? 1 : 0);
    }

    @Test
    void illegalTransitionIsRejectedWithStableCode() {
        var failure = assertThrows(CatalogException.class,
                () -> AdmissionImportState.assertTransition(
                        AdmissionImportState.DRAFT, AdmissionImportState.PUBLISHED));
        assertEquals("INVALID_TRANSITION", failure.code());
        assertEquals(409, failure.status().value());
        assertDoesNotThrow(() -> AdmissionImportState.assertTransition(
                AdmissionImportState.APPROVED, AdmissionImportState.PUBLISHED));
    }
}
