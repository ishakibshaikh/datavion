-- Synthetic SQL Server Management Studio-style schema-only script.
CREATE SCHEMA [sales];
GO
CREATE TABLE [sales].[Customers] (
    [CustomerID] INT NOT NULL PRIMARY KEY,
    [Display Name] NVARCHAR(128) NOT NULL
)
GO
CREATE TABLE [sales].[Orders] (
    [OrderID] INT NOT NULL PRIMARY KEY,
    [CustomerID] INT,
    CONSTRAINT [FK_Orders_Customers] FOREIGN KEY ([CustomerID])
        REFERENCES [sales].[Customers] ([CustomerID])
);
GO
CREATE VIEW [sales].[OrderSummary] AS SELECT o.[OrderID] FROM [sales].[Orders] o;
GO
-- GO on a quoted line is not a batch terminator.
CREATE TABLE [sales].[GO Reference] ([GO] NVARCHAR(32) DEFAULT 'GO');
GO
