package com.xsuperplay.gaobao.catalog;

import com.zaxxer.hikari.HikariDataSource;
import javax.sql.DataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.jdbc.autoconfigure.DataSourceProperties;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.PlatformTransactionManager;

/**
 * Two physical pools over the same MySQL schema.
 *
 * The holiday reader stays read-only (least privilege). Admin write operations
 * get a dedicated pool from {@code CATALOG_WRITE_*}, authenticated as the
 * least-privilege {@code gaobao_writer} account, so a runaway read query can
 * never consume the write connection budget.
 *
 * <p>Writer credentials are never silently borrowed from the reader. The write
 * domain is fail-closed: when {@code CATALOG_WRITE_*} is present but incomplete
 * (and {@code CATALOG_WRITE_ALLOW_READER_FALLBACK} is not explicitly true), the
 * application refuses to start. When no writer configuration is supplied at all
 * the write pool is bound to an intentionally unusable URL so write attempts
 * fail instead of accidentally running with reader privileges.
 */
@Configuration
public class CatalogDataSourceConfig {

    private static final Logger log = LoggerFactory.getLogger(CatalogDataSourceConfig.class);

    /** Deliberately unroutable: used only when write is disabled (never reader creds). */
    static final String DISABLED_WRITE_URL =
            "jdbc:mysql://catalog-write-disabled.invalid:3306/gaobao_write_disabled";

    @Bean
    @Primary
    @ConfigurationProperties("spring.datasource")
    public DataSourceProperties catalogDataSourceProperties() {
        return new DataSourceProperties();
    }

    @Bean(name = "dataSource")
    @Primary
    @ConfigurationProperties("spring.datasource.hikari")
    public HikariDataSource catalogDataSource(
            @Qualifier("catalogDataSourceProperties") DataSourceProperties properties) {
        return properties.initializeDataSourceBuilder().type(HikariDataSource.class).build();
    }

    @Bean
    @Primary
    public NamedParameterJdbcTemplate namedParameterJdbcTemplate(
            @Qualifier("dataSource") DataSource dataSource) {
        return new NamedParameterJdbcTemplate(dataSource);
    }

    @Bean
    @Primary
    public JdbcTemplate jdbcTemplate(@Qualifier("dataSource") DataSource dataSource) {
        return new JdbcTemplate(dataSource);
    }

    @Bean
    @Primary
    public PlatformTransactionManager transactionManager(@Qualifier("dataSource") DataSource dataSource) {
        return new DataSourceTransactionManager(dataSource);
    }

    @Bean(name = "writeDataSource")
    public HikariDataSource writeDataSource(
            Environment env,
            @Qualifier("catalogDataSourceProperties") DataSourceProperties readProperties) {
        WriterConfig config = resolveWriterConfig(env, readProperties);
        switch (config.mode) {
            case READER_FALLBACK -> log.warn(
                    "CATALOG_WRITE_ALLOW_READER_FALLBACK=true with incomplete writer config: "
                            + "the admin write pool is using reader credentials. This insecure opt-in "
                            + "should only be used for throwaway local tests.");
            case DISABLED -> log.warn(
                    "Catalog write pool is disabled (no CATALOG_WRITE_* config or CATALOG_WRITE_ENABLED=false); "
                            + "admin write endpoints fail closed until least-privilege writer credentials are set.");
            case CONFIGURED -> { }
        }
        int poolSize = Integer.parseInt(
                env.getProperty("CATALOG_WRITE_POOL_SIZE", env.getProperty("catalog.write.pool-size", "5")));
        HikariDataSource dataSource = new HikariDataSource();
        dataSource.setPoolName("catalog-write");
        dataSource.setJdbcUrl(config.url);
        dataSource.setUsername(config.username);
        dataSource.setPassword(config.password == null ? "" : config.password);
        dataSource.setReadOnly(false);
        dataSource.setMaximumPoolSize(poolSize);
        dataSource.setConnectionTimeout(3000);
        return dataSource;
    }

    /**
     * Pure resolution of writer settings, isolated from Hikari for unit testing.
     *
     * <ul>
     *   <li>Complete {@code CATALOG_WRITE_*} wins, even with {@code CATALOG_WRITE_ENABLED=false}.</li>
     *   <li>Incomplete config is allowed only with an explicit
     *       {@code CATALOG_WRITE_ALLOW_READER_FALLBACK=true} (reader credentials).</li>
     *   <li>Incomplete config with write enabled (default whenever any writer value is
     *       present) fails fast, never silently borrowing reader credentials.</li>
     *   <li>No writer config and write not explicitly enabled yields a disabled pool.</li>
     * </ul>
     */
    static WriterConfig resolveWriterConfig(Environment env, DataSourceProperties readProperties) {
        String url = firstNonBlank(
                env.getProperty("CATALOG_WRITE_JDBC_URL"), env.getProperty("catalog.write.jdbc-url"));
        String username = firstNonBlank(
                env.getProperty("CATALOG_WRITE_USER"),
                env.getProperty("CATALOG_WRITE_DB_USER"),
                env.getProperty("catalog.write.username"));
        String password = firstNonNull(
                env.getProperty("CATALOG_WRITE_PASSWORD"),
                env.getProperty("CATALOG_WRITE_DB_PASSWORD"),
                env.getProperty("catalog.write.password"));

        boolean fallbackAllowed = Boolean.parseBoolean(
                firstNonBlank(env.getProperty("CATALOG_WRITE_ALLOW_READER_FALLBACK"), "false"));
        boolean configured = url != null && username != null && password != null && !password.isBlank();
        boolean anyWriterConfig = url != null || username != null || (password != null && !password.isBlank());
        Boolean enabledOverride = parseNullableBoolean(env.getProperty("CATALOG_WRITE_ENABLED"));
        boolean writeEnabled = enabledOverride != null ? enabledOverride : anyWriterConfig;

        if (configured) {
            return WriterConfig.configured(url, username, password);
        }
        if (fallbackAllowed) {
            return WriterConfig.readerFallback(
                    readProperties.getUrl(), readProperties.getUsername(), readProperties.getPassword());
        }
        if (writeEnabled) {
            StringBuilder missing = new StringBuilder();
            if (url == null) {
                missing.append(" CATALOG_WRITE_JDBC_URL");
            }
            if (username == null) {
                missing.append(" CATALOG_WRITE_USER");
            }
            if (password == null || password.isBlank()) {
                missing.append(" CATALOG_WRITE_PASSWORD");
            }
            throw new IllegalStateException(
                    "Catalog admin write pool is enabled but writer configuration is incomplete: missing"
                            + missing
                            + ". Configure the least-privilege gaobao_writer CATALOG_WRITE_* variables, or "
                            + "explicitly set CATALOG_WRITE_ALLOW_READER_FALLBACK=true to opt into the insecure "
                            + "reader-credential fallback. Refusing to start with implicit writer privileges.");
        }
        return WriterConfig.disabled();
    }

    private static String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        return null;
    }

    private static String firstNonNull(String... values) {
        for (String value : values) {
            if (value != null) {
                return value;
            }
        }
        return null;
    }

    private static Boolean parseNullableBoolean(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        if ("true".equalsIgnoreCase(raw.trim())) {
            return Boolean.TRUE;
        }
        if ("false".equalsIgnoreCase(raw.trim())) {
            return Boolean.FALSE;
        }
        throw new IllegalStateException(
                "CATALOG_WRITE_ENABLED must be 'true' or 'false' when set, but was '" + raw.trim() + "'");
    }

    /** Immutable result of {@link #resolveWriterConfig(Environment, DataSourceProperties)}. */
    static final class WriterConfig {
        enum Mode {
            CONFIGURED,
            READER_FALLBACK,
            DISABLED
        }

        final Mode mode;
        final String url;
        final String username;
        final String password;

        private WriterConfig(Mode mode, String url, String username, String password) {
            this.mode = mode;
            this.url = url;
            this.username = username;
            this.password = password;
        }

        static WriterConfig configured(String url, String username, String password) {
            return new WriterConfig(Mode.CONFIGURED, url, username, password);
        }

        static WriterConfig readerFallback(String url, String username, String password) {
            return new WriterConfig(Mode.READER_FALLBACK, url, username, password == null ? "" : password);
        }

        static WriterConfig disabled() {
            return new WriterConfig(Mode.DISABLED, DISABLED_WRITE_URL, "catalog_write_disabled", "");
        }
    }

    @Bean(name = "writeJdbcTemplate")
    public NamedParameterJdbcTemplate writeJdbcTemplate(@Qualifier("writeDataSource") DataSource dataSource) {
        return new NamedParameterJdbcTemplate(dataSource);
    }

    @Bean(name = "writeTransactionManager")
    public PlatformTransactionManager writeTransactionManager(
            @Qualifier("writeDataSource") DataSource dataSource) {
        return new DataSourceTransactionManager(dataSource);
    }
}
