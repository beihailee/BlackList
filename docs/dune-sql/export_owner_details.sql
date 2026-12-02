-- Dune 标签项目元数据（labels.owner_details 全量）：名称、类别、国家、官网
SELECT owner_key, name, website, primary_category, category_tags, country_name, description
FROM labels.owner_details
