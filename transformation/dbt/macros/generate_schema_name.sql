-- Use the configured schema as-is (curated, snapshots, marts) instead of
-- dbt's default "<target>_<schema>" naming, so models land in the datasets
-- created by Terraform.
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}