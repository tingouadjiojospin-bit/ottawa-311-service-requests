# Power BI Dashboard Guide

This guide builds a 4-page report from the files in `data/powerbi/`.
It takes about one hour in Power BI Desktop.

## 1. Load the data

1. Download this repository (Code > Download ZIP) and unzip it.
2. In Power BI Desktop: **Home > Get data > More... > Parquet**, and select `data/powerbi/service_requests.parquet`.
3. **Get data > Text/CSV**, select `data/powerbi/wards.csv`, then **Load**.
4. Click **Transform data** and, in the `service_requests` table, set the type of `opened_date` and `closed_date` to **Date**,
   and `ward` and `resolution_days` to **Whole number**. Click **Close & Apply**.

## 2. Add a date table

**Modeling > New table**:

~~~DAX
Calendar =
ADDCOLUMNS (
    CALENDAR ( DATE ( 2025, 1, 1 ), DATE ( 2026, 12, 31 ) ),
    "Year", YEAR ( [Date] ),
    "Month Number", MONTH ( [Date] ),
    "Month", FORMAT ( [Date], "MMM" ),
    "Year-Month", FORMAT ( [Date], "YYYY-MM" ),
    "Weekday Number", WEEKDAY ( [Date], 2 ),
    "Weekday", FORMAT ( [Date], "ddd" )
)
~~~

Select the table, then **Table tools > Mark as date table** (column `Date`).
Sort `Month` by `Month Number` and `Weekday` by `Weekday Number` (Column tools > Sort by column).

## 3. Relationships

In the **Model view**, create these two relationships (one to many, single direction):

| From (one) | To (many) |
|------------|-----------|
| `Calendar[Date]` | `service_requests[opened_date]` |
| `wards[ward]` | `service_requests[ward]` |

## 4. DAX measures

Create them in the `service_requests` table (**New measure**):

~~~DAX
Total Requests = COUNTROWS ( service_requests )

Resolved Requests = CALCULATE ( [Total Requests], service_requests[status] = "Resolved" )

Active Requests = CALCULATE ( [Total Requests], service_requests[status] = "Active" )

Resolution Rate % = DIVIDE ( [Resolved Requests], [Total Requests] )

Median Days to Resolve =
CALCULATE ( MEDIAN ( service_requests[resolution_days] ), service_requests[status] = "Resolved" )

Resolved Within 1 Day % =
DIVIDE (
    CALCULATE ( [Total Requests], service_requests[resolution_days] <= 1 && NOT ISBLANK ( service_requests[resolution_days] ) ),
    CALCULATE ( [Total Requests], NOT ISBLANK ( service_requests[resolution_days] ) )
)

Online Share % =
DIVIDE ( CALCULATE ( [Total Requests], service_requests[channel_group] = "Online" ), [Total Requests] )

Requests per 1,000 Residents =
DIVIDE (
    CALCULATE ( [Total Requests], NOT ISBLANK ( service_requests[ward] ) ),
    SUM ( wards[population_2021] )
) * 1000

Requests YoY % =
VAR LastYear = CALCULATE ( [Total Requests], SAMEPERIODLASTYEAR ( Calendar[Date] ) )
RETURN DIVIDE ( [Total Requests] - LastYear, LastYear )
~~~

Note: `resolution_days` is empty for the 160,744 requests closed in the May 2026 mass closure (`bulk_closed` = True), so they are not counted in the resolution time measures. In DAX an empty value is treated as 0 in a comparison like <= 1, which is why the measure also checks NOT ISBLANK.

Format the % measures as percentage and `Median Days to Resolve` with 0 decimals.

## 5. Report pages

**Page 1 - Overview**
- 4 cards: Total Requests, Resolution Rate %, Median Days to Resolve, Online Share %
- Line chart: X = `Calendar[Year-Month]`, Y = Total Requests, Legend = `category` (filter on the top 5 categories)
- Bar chart: Total Requests by `category`
- Slicers: `Calendar[Year]`, `category`, `channel_group`

**Page 2 - Wards**
- Bar chart: Requests per 1,000 Residents by `wards[ward_name]`, colored by `wards[sector]` (filter Year = 2025 to compare a full year)
- Table: ward_name, population_2021, Total Requests, Requests per 1,000 Residents, Median Days to Resolve
- Optional: a map with `latitude` and `longitude` is not possible here because most requests have no coordinates, so use the bar chart instead

**Page 3 - Service performance**
- Bar chart: Median Days to Resolve by `category`
- Matrix: rows = `category`, columns = `Calendar[Year]`, values = Resolved Within 1 Day %
- Column chart: Active Requests by `category`

**Page 4 - Channels and timing**
- Donut chart: Total Requests by `channel_group`
- Line chart: Online Share % by `Calendar[Year-Month]`
- Column chart: Total Requests by `Calendar[Weekday]`

## 6. Check your numbers

With no filter, the report should show:

| Measure | Expected value |
|---------|----------------|
| Total Requests | 717,607 |
| Resolution Rate % | 94.8% |
| Requests per 1,000 Residents, Somerset, 2025 | 488.7 |
| Median Days to Resolve, Roads and Transportation | 4 |
| Resolved Within 1 Day %, Parking Control Enforcement | 96.1% |

## 7. Share it

Save the report as `powerbi/ottawa_311_dashboard.pbix`, take a screenshot of each page,
add them to `assets/` and show them in the README.
