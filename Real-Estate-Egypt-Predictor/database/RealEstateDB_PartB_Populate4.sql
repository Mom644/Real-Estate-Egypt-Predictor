/* =====================================================================
   RealEstateDB - Part B: populate the tables from dbo.stg_Import
   (the table created by the SSMS "Import Flat File" wizard)

   Run this AFTER:
     1) The tables were created (the original script already did this)
     2) The CSV was imported into a table named  dbo.stg_Import
   ===================================================================== */
USE RealEstateDB;
GO

-- Safety check: stop with a clear message if the import table is missing
IF OBJECT_ID(N'dbo.stg_Import') IS NULL
    RAISERROR(N'dbo.stg_Import not found. Import the CSV first (Tasks > Import Flat File).', 16, 1);
GO

SELECT COUNT(*) AS imported_rows FROM dbo.stg_Import;      -- expect 17,166
GO

/* ---- Clean any earlier partial load (child tables first) ---- */
DELETE FROM dbo.Listing;
DELETE FROM dbo.Subdistrict;
DELETE FROM dbo.District;
DELETE FROM dbo.Town;
DELETE FROM dbo.City;
DELETE FROM dbo.ListingCategory;
DELETE FROM dbo.CompletionStatus;
DELETE FROM dbo.FurnishedStatus;
DELETE FROM dbo.ListingLevel;

DBCC CHECKIDENT ('dbo.Listing',          RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.Subdistrict',      RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.District',         RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.Town',             RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.City',             RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.ListingCategory',  RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.CompletionStatus', RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.FurnishedStatus',  RESEED, 0) WITH NO_INFOMSGS;
DBCC CHECKIDENT ('dbo.ListingLevel',     RESEED, 0) WITH NO_INFOMSGS;
GO

/* ---- Lookups ---- */
INSERT dbo.ListingCategory(category_name)
SELECT DISTINCT LTRIM(RTRIM(category)) FROM dbo.stg_Import ORDER BY 1;

INSERT dbo.CompletionStatus(completion_status_name)
SELECT DISTINCT LTRIM(RTRIM(completion_status)) FROM dbo.stg_Import ORDER BY 1;

INSERT dbo.FurnishedStatus(furnished_name)
SELECT DISTINCT LTRIM(RTRIM(furnished)) FROM dbo.stg_Import ORDER BY 1;

INSERT dbo.ListingLevel(level_name)
SELECT DISTINCT LTRIM(RTRIM(listing_level)) FROM dbo.stg_Import ORDER BY 1;
GO

/* ---- Location hierarchy ---- */
INSERT dbo.City(city_name)
SELECT DISTINCT LTRIM(RTRIM(city)) FROM dbo.stg_Import ORDER BY 1;

INSERT dbo.Town(city_id, town_name)
SELECT DISTINCT c.city_id, LTRIM(RTRIM(s.town))
FROM dbo.stg_Import s
JOIN dbo.City c ON c.city_name = LTRIM(RTRIM(s.city));

INSERT dbo.District(town_id, district_name)
SELECT DISTINCT t.town_id, LTRIM(RTRIM(s.district))
FROM dbo.stg_Import s
JOIN dbo.City c ON c.city_name = LTRIM(RTRIM(s.city))
JOIN dbo.Town t ON t.city_id = c.city_id AND t.town_name = LTRIM(RTRIM(s.town));

INSERT dbo.Subdistrict(district_id, subdistrict_name)
SELECT DISTINCT d.district_id, LTRIM(RTRIM(s.subdistrict))
FROM dbo.stg_Import s
JOIN dbo.City c     ON c.city_name = LTRIM(RTRIM(s.city))
JOIN dbo.Town t     ON t.city_id = c.city_id AND t.town_name = LTRIM(RTRIM(s.town))
JOIN dbo.District d ON d.town_id = t.town_id AND d.district_name = LTRIM(RTRIM(s.district));
GO

/* ---- Fact table (DISTINCT removes the exact duplicate rows) ---- */
INSERT dbo.Listing
    (subdistrict_id, category_id, completion_status_id, furnished_id, level_id,
     price_egp, area_sqm, bedrooms, bathrooms, latitude, longitude,
     is_new_construction, is_direct_from_developer)
SELECT DISTINCT
    sd.subdistrict_id, cat.category_id, cs.completion_status_id, f.furnished_id, lv.level_id,
    TRY_CAST(s.price_egp  AS DECIMAL(14,2)),
    TRY_CAST(s.area_value AS DECIMAL(8,2)),
    TRY_CAST(s.bedrooms   AS TINYINT),
    TRY_CAST(s.bathrooms  AS TINYINT),
    TRY_CAST(s.lat AS DECIMAL(9,6)),
    TRY_CAST(s.lon AS DECIMAL(9,6)),
    CASE WHEN CAST(s.is_new_construction AS NVARCHAR(10)) IN (N'True', N'1') THEN 1 ELSE 0 END,
    CASE WHEN CAST(s.is_direct_from_dev  AS NVARCHAR(10)) IN (N'True', N'1') THEN 1 ELSE 0 END
FROM dbo.stg_Import s
JOIN dbo.City c            ON c.city_name = LTRIM(RTRIM(s.city))
JOIN dbo.Town t            ON t.city_id = c.city_id AND t.town_name = LTRIM(RTRIM(s.town))
JOIN dbo.District d        ON d.town_id = t.town_id AND d.district_name = LTRIM(RTRIM(s.district))
JOIN dbo.Subdistrict sd    ON sd.district_id = d.district_id AND sd.subdistrict_name = LTRIM(RTRIM(s.subdistrict))
JOIN dbo.ListingCategory cat   ON cat.category_name = LTRIM(RTRIM(s.category))
JOIN dbo.CompletionStatus cs   ON cs.completion_status_name = LTRIM(RTRIM(s.completion_status))
JOIN dbo.FurnishedStatus f     ON f.furnished_name = LTRIM(RTRIM(s.furnished))
JOIN dbo.ListingLevel lv       ON lv.level_name = LTRIM(RTRIM(s.listing_level));
GO

/* ---- Sanity check: expect 16926 / 2 / 35 / 311 / 987 ---- */
SELECT 'Listing' AS tbl, COUNT(*) AS cnt FROM dbo.Listing
UNION ALL SELECT 'City',        COUNT(*) FROM dbo.City
UNION ALL SELECT 'Town',        COUNT(*) FROM dbo.Town
UNION ALL SELECT 'District',    COUNT(*) FROM dbo.District
UNION ALL SELECT 'Subdistrict', COUNT(*) FROM dbo.Subdistrict;
GO

/* ---- Quick test query ---- */
SELECT TOP 10 city_name, town_name, category, price_egp, area_sqm, price_per_meter
FROM dbo.vw_ListingDetails
ORDER BY price_egp DESC;
GO
