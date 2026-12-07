# Ottawa 311 Service Requests: SQL + Power BI Analysis

What do Ottawa residents ask the City for, where, and how fast do they get an answer?
This project takes **717,607 service requests** from the City of Ottawa 311 open data (January 2025 to December 2026),
cleans them with Python, loads them into a **SQLite** database, answers business questions with **SQL**
and prepares a clean model for a **Power BI** dashboard.

**Tools:** Python (pandas), SQL (SQLite, CTEs, window functions), Power BI (DAX), matplotlib

## Key findings

- **Garbage and Recycling is 1 request out of 3** (31.9%). The most common single request type is organics (green bin) collection, with 53,843 requests.
- **Response time depends a lot on the service.** 96% of parking complaints are closed within a day. The median is 4 days for Roads and Transportation, 7 days for Water and the Environment and 15 days for Licenses and Permits.
- **Data quality issue found:** between May 14 and May 22, 2026 the City closed **160,744 old requests** in 9 days (up to 23,000 per day, against about 680 on a normal day). Their closed date is not a real resolution date, so they are flagged and left out of the resolution times. Without this step, the median for Roads and Transportation would be 162 days instead of 4.
- **Downtown wards use 311 the most.** Somerset has 489 requests per 1,000 residents in 2025, followed by Kitchissippi, Rideau-Vanier and Capital. Urban wards average 349 per 1,000 residents, against 309 for suburban and 306 for rural wards.
- **One event can change the whole picture.** In July 2026 there were **7,233 basement flooding requests** in one month, which explains the big spike in Water and the Environment.
- **Online is now the main channel.** Online requests went from 46.6% of the total in 2025 to 50.8% in 2026. Phone and walk-in requests are now under 2%.
- **Weekdays are twice as busy** as weekends (about 1,200 requests per day against 580).
- **Backlog:** 26,691 requests are still active. Roads and Transportation has 10,809 of them, and 7,767 have been open for more than 90 days.

![Monthly volume](assets/monthly_volume.png)

![Requests per 1,000 residents](assets/requests_per_1000_by_ward.png)

![Resolution time](assets/resolution_time.png)

## SQL analysis

All queries are in [`sql/analysis.sql`](sql/analysis.sql) and their results are saved in [`results/`](results).

| # | Question | SQL used |
|---|----------|----------|
| 01 | Overall volume, status and online share | aggregates, conditional sums |
| 02 | Which categories get the most requests, 2025 vs 2026 | GROUP BY, scalar subquery |
| 03 | Monthly volume by category | strftime, GROUP BY |
| 04 | Top 15 detailed request types | GROUP BY, LIMIT |
| 05 | Median and 90th percentile resolution time by category | CTE, ROW_NUMBER, COUNT OVER |
| 06 | Requests per 1,000 residents by ward (2025) | LEFT JOIN with census data, RANK |
| 07 | Top category in each ward | CTE, ROW_NUMBER, SUM OVER |
| 08 | Channel mix by year | window share (SUM OVER PARTITION) |
| 09 | Day of week pattern | CASE, COUNT DISTINCT |
| 10 | Active backlog and age of open requests | julianday, subquery |
| 11 | Data quality check: mass closures by category | conditional sums |

Example: SQLite has no MEDIAN function, so query 05 computes it with window functions:

~~~sql
WITH ranked AS (
    SELECT category, resolution_days,
           ROW_NUMBER() OVER (PARTITION BY category ORDER BY resolution_days) AS rn,
           COUNT(*)     OVER (PARTITION BY category)                          AS n
    FROM service_requests
    WHERE status = 'Resolved' AND resolution_days IS NOT NULL
)
SELECT category,
       AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN resolution_days END) AS median_days,
       MAX(CASE WHEN rn = CAST(0.9 * n AS INTEGER) THEN resolution_days END)    AS p90_days
FROM ranked
GROUP BY category;
~~~

## Power BI dashboard

A 4-page report built in Power BI Desktop with a star schema (fact table, ward table and a DAX date table) and 9 DAX measures.

**[Download the Power BI file (.pbix)](https://github.com/tingouadjiojospin-bit/ottawa-311-service-requests/releases/download/v1.0/ottawa_311_dashboard.pbix)** (27 MB, from the v1.0 release)

**Overview:** volume, resolution rate, median days to resolve and online share, with monthly trend by category.

![Power BI overview](assets/powerbi_overview.png)

**Wards:** requests per 1,000 residents in 2025, by ward and sector.

![Power BI wards](assets/powerbi_wards.png)

**Service performance:** median days to resolve, share resolved within 1 day and active backlog by category.

![Power BI performance](assets/powerbi_performance.png)

**Channels and timing:** channel mix, online share by month and requests by day of week.

![Power BI channels](assets/powerbi_channels.png)

The clean tables for Power BI are in [`data/powerbi/`](data/powerbi): `service_requests.parquet` (fact table) and `wards.csv` (ward name, sector and 2021 population).
The data model, DAX measures and report pages are explained step by step in [`POWERBI_GUIDE.md`](POWERBI_GUIDE.md).

## Data

| Source | Use |
|--------|-----|
| [City of Ottawa 311 service requests](https://open.ottawa.ca/) (current and last year files) | all requests: type, description, ward, channel, open and close dates |
| [2021 Census, ward data](https://open.ottawa.ca/) (City of Ottawa) | population of the 24 wards |
| [Wards 2022-2026](https://open.ottawa.ca/) (City of Ottawa) | ward sector (urban, suburban, rural) |

Data from the City of Ottawa, used under the Open Government Licence - City of Ottawa.

**Cleaning steps:** keep the English part of the bilingual labels, replace the `\N` markers with real missing values,
parse the dates, compute the resolution time only for resolved requests, flag the May 2026 mass closures (days with more than 10 times the normal number of closures), group the 11 channels into 4 groups
(Online, City staff, Phone, In person) and remove duplicate request IDs. One malformed line in the source file is skipped.

## Limitations

- 10.6% of the requests have no ward, so they are left out of the ward comparison.
- Population is from the 2021 Census while requests are from 2025, so rates per 1,000 residents are approximate.
- Resolution time only counts closed requests that were not part of the May 2026 mass closure. Many of the flagged requests were probably slow ones, so real times for some categories (Roads, Water) are likely longer than shown.
- Recent requests that take a long time are not closed yet, so 2026 times look a bit shorter than they really are.
- December 2026 is a partial month (data until December 7).

## How to run

~~~bash
pip install -r requirements.txt
python build_database.py   # downloads the data, builds data/ottawa_311.db and the Power BI files
python run_analysis.py     # runs the SQL queries, saves results/ and assets/
~~~

## Project structure

~~~
├── build_database.py      # download, clean, load into SQLite, export for Power BI
├── run_analysis.py        # run the SQL queries and draw the charts
├── sql/
│   ├── schema.sql         # tables
│   └── analysis.sql       # 11 analysis queries
├── data/powerbi/          # clean files for Power BI
├── results/               # query results (CSV)
├── assets/                # charts and Power BI screenshots
└── POWERBI_GUIDE.md       # how to build the dashboard
~~~

## Author

**Jospin Ngouadjio** - [GitHub](https://github.com/tingouadjiojospin-bit) · [LinkedIn](https://www.linkedin.com/in/jospin-ngouadjio-06255618a)
