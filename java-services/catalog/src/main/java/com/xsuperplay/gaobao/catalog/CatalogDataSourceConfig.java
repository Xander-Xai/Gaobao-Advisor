package com.xsuperplay.gaobao.catalog;

import com.zaxxer.hikari.HikariDataSource;
import javax.sql.DataSource;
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
 * get a dedicated pool from {@code CATALOG_WRITE_*} so a runaway read query can
 * never consume the write connection budget. When the write variables are not
 * configured the write pool falls back to the read connection; that keeps the
 * existing unit/integration tests and local demo profiles working untouched.
 */
@Configuration
public class CatalogDataSourceConfig {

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
        String url = env.getProperty("CATALOG_WRITE_JDBC_URL", env.getProperty("catalog.write.jdbc-url"));
        if (url == null || url.isBlank()) {
            url = readProperties.getUrl();
        }
        String username = env.getProperty("CATALOG_WRITE_USER",
                env.getProperty("CATALOG_WRITE_DB_USER", env.getProperty("catalog.write.username")));
        if (username == null || username.isBlank()) {
            username = readProperties.getUsername();
        }
        String password = env.getProperty("CATALOG_WRITE_PASSWORD",
                env.getProperty("CATALOG_WRITE_DB_PASSWORD", env.getProperty("catalog.write.password")));
        if (password == null) {
            password = readProperties.getPassword();
        }
        int poolSize = Integer.parseInt(
                env.getProperty("CATALOG_WRITE_POOL_SIZE", env.getProperty("catalog.write.pool-size", "5")));
        HikariDataSource dataSource = new HikariDataSource();
        dataSource.setPoolName("catalog-write");
        dataSource.setJdbcUrl(url);
        dataSource.setUsername(username);
        dataSource.setPassword(password == null ? "" : password);
        dataSource.setReadOnly(false);
        dataSource.setMaximumPoolSize(poolSize);
        dataSource.setConnectionTimeout(3000);
        return dataSource;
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
