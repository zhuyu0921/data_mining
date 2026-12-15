-- Synthetic sales summary query (runnable against SQLite/PostgreSQL/GaussDB/MySQL)
SELECT
    region,
    COUNT(*) AS order_count,
    SUM(amount) AS total_amount
FROM sales
WHERE amount >= 100
GROUP BY region
ORDER BY total_amount DESC;
