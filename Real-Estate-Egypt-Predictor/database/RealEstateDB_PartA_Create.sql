/* =====================================================================
   RealEstateDB - Part A: create the database, tables and view
   (rebuilt from RealEstateDB_PartB_Populate4.sql, which defines every
    table, column and join it needs)

   Order of work:
     1) Run THIS script in SSMS (safe to re-run: it never drops data).
     2) Import cleaned_real_estate.csv into RealEstateDB as table dbo.stg_Import
        (right-click RealEstateDB > Tasks > Import Flat File...).
     3) Run RealEstateDB_PartB_Populate4.sql.
   ===================================================================== */
IF DB_ID(N'RealEstateDB') IS NULL
    CREATE DATABASE RealEstateDB;
GO
USE RealEstateDB;
GO

/* ---- Lookup tables ---- */
IF OBJECT_ID(N'dbo.ListingCategory') IS NULL
CREATE TABLE dbo.ListingCategory(
    category_id   INT IDENTITY(1,1) CONSTRAINT PK_ListingCategory PRIMARY KEY,
    category_name NVARCHAR(50) NOT NULL CONSTRAINT UQ_ListingCategory UNIQUE);

IF OBJECT_ID(N'dbo.CompletionStatus') IS NULL
CREATE TABLE dbo.CompletionStatus(
    completion_status_id   INT IDENTITY(1,1) CONSTRAINT PK_CompletionStatus PRIMARY KEY,
    completion_status_name NVARCHAR(50) NOT NULL CONSTRAINT UQ_CompletionStatus UNIQUE);

IF OBJECT_ID(N'dbo.FurnishedStatus') IS NULL
CREATE TABLE dbo.FurnishedStatus(
    furnished_id   INT IDENTITY(1,1) CONSTRAINT PK_FurnishedStatus PRIMARY KEY,
    furnished_name NVARCHAR(50) NOT NULL CONSTRAINT UQ_FurnishedStatus UNIQUE);

IF OBJECT_ID(N'dbo.ListingLevel') IS NULL
CREATE TABLE dbo.ListingLevel(
    level_id   INT IDENTITY(1,1) CONSTRAINT PK_ListingLevel PRIMARY KEY,
    level_name NVARCHAR(50) NOT NULL CONSTRAINT UQ_ListingLevel UNIQUE);
GO

/* ---- Location hierarchy: City > Town > District > Subdistrict ---- */
IF OBJECT_ID(N'dbo.City') IS NULL
CREATE TABLE dbo.City(
    city_id   INT IDENTITY(1,1) CONSTRAINT PK_City PRIMARY KEY,
    city_name NVARCHAR(100) NOT NULL CONSTRAINT UQ_City UNIQUE);

IF OBJECT_ID(N'dbo.Town') IS NULL
CREATE TABLE dbo.Town(
    town_id   INT IDENTITY(1,1) CONSTRAINT PK_Town PRIMARY KEY,
    city_id   INT NOT NULL CONSTRAINT FK_Town_City REFERENCES dbo.City(city_id),
    town_name NVARCHAR(150) NOT NULL,
    CONSTRAINT UQ_Town UNIQUE (city_id, town_name));

IF OBJECT_ID(N'dbo.District') IS NULL
CREATE TABLE dbo.District(
    district_id   INT IDENTITY(1,1) CONSTRAINT PK_District PRIMARY KEY,
    town_id       INT NOT NULL CONSTRAINT FK_District_Town REFERENCES dbo.Town(town_id),
    district_name NVARCHAR(200) NOT NULL,
    CONSTRAINT UQ_District UNIQUE (town_id, district_name));

IF OBJECT_ID(N'dbo.Subdistrict') IS NULL
CREATE TABLE dbo.Subdistrict(
    subdistrict_id   INT IDENTITY(1,1) CONSTRAINT PK_Subdistrict PRIMARY KEY,
    district_id      INT NOT NULL CONSTRAINT FK_Subdistrict_District REFERENCES dbo.District(district_id),
    subdistrict_name NVARCHAR(250) NOT NULL,
    CONSTRAINT UQ_Subdistrict UNIQUE (district_id, subdistrict_name));
GO

/* ---- Fact table ---- */
IF OBJECT_ID(N'dbo.Listing') IS NULL
CREATE TABLE dbo.Listing(
    listing_id               INT IDENTITY(1,1) CONSTRAINT PK_Listing PRIMARY KEY,
    subdistrict_id           INT NOT NULL CONSTRAINT FK_Listing_Subdistrict REFERENCES dbo.Subdistrict(subdistrict_id),
    category_id              INT NOT NULL CONSTRAINT FK_Listing_Category    REFERENCES dbo.ListingCategory(category_id),
    completion_status_id     INT NOT NULL CONSTRAINT FK_Listing_Completion  REFERENCES dbo.CompletionStatus(completion_status_id),
    furnished_id             INT NOT NULL CONSTRAINT FK_Listing_Furnished   REFERENCES dbo.FurnishedStatus(furnished_id),
    level_id                 INT NOT NULL CONSTRAINT FK_Listing_Level       REFERENCES dbo.ListingLevel(level_id),
    price_egp                DECIMAL(14,2) NULL,
    area_sqm                 DECIMAL(8,2)  NULL,
    bedrooms                 TINYINT       NULL,
    bathrooms                TINYINT       NULL,
    latitude                 DECIMAL(9,6)  NULL,
    longitude                DECIMAL(9,6)  NULL,
    is_new_construction      BIT NOT NULL CONSTRAINT DF_Listing_new DEFAULT 0,
    is_direct_from_developer BIT NOT NULL CONSTRAINT DF_Listing_dev DEFAULT 0);
GO

/* ---- Convenience view (used by the test query at the end of Part B) ---- */
CREATE OR ALTER VIEW dbo.vw_ListingDetails AS
SELECT  l.listing_id,
        c.city_name, t.town_name, d.district_name, sd.subdistrict_name,
        cat.category_name AS category,
        cs.completion_status_name AS completion_status,
        f.furnished_name AS furnished,
        lv.level_name AS listing_level,
        l.price_egp, l.area_sqm,
        CAST(l.price_egp / NULLIF(l.area_sqm, 0) AS DECIMAL(14,2)) AS price_per_meter,
        l.bedrooms, l.bathrooms, l.latitude, l.longitude,
        l.is_new_construction, l.is_direct_from_developer
FROM dbo.Listing l
JOIN dbo.Subdistrict sd      ON sd.subdistrict_id = l.subdistrict_id
JOIN dbo.District d          ON d.district_id = sd.district_id
JOIN dbo.Town t              ON t.town_id = d.town_id
JOIN dbo.City c              ON c.city_id = t.city_id
JOIN dbo.ListingCategory cat ON cat.category_id = l.category_id
JOIN dbo.CompletionStatus cs ON cs.completion_status_id = l.completion_status_id
JOIN dbo.FurnishedStatus f   ON f.furnished_id = l.furnished_id
JOIN dbo.ListingLevel lv     ON lv.level_id = l.level_id;
GO

SELECT name AS created_table FROM sys.tables ORDER BY name;
GO
