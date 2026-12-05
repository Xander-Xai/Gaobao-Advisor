package com.xsuperplay.gaobao.catalog;

/** Authenticated admin identity resolved from a bearer token on the server. */
public record AdminPrincipal(String actor, String role) {

    public boolean hasRole(String required) {
        if (role == null) {
            return false;
        }
        return "admin".equals(role) || role.equals(required);
    }
}
