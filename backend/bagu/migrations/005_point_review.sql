-- 展示过的要点固定到轮次，刷新后不能切回无提示的回忆评分。
ALTER TABLE turn ADD COLUMN point_options TEXT;
