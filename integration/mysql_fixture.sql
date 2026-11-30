USE datavion_fixture;
CREATE TABLE Inventory (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    parent_id INTEGER,
    score INTEGER NOT NULL DEFAULT 7,
    doubled INTEGER GENERATED ALWAYS AS (score * 2) STORED,
    CONSTRAINT score_check CHECK (score > 0),
    CONSTRAINT score_unique UNIQUE (id, score),
    CONSTRAINT parent_fk FOREIGN KEY (parent_id) REFERENCES Inventory (id)
);
CREATE INDEX score_idx ON Inventory (score);
CREATE VIEW Summary AS SELECT id FROM Inventory;
CREATE USER 'dv_metadata_reader'@'%' IDENTIFIED BY 'synthetic-ci-reader';
GRANT REFERENCES ON datavion_fixture.* TO 'dv_metadata_reader'@'%';
GRANT SHOW VIEW ON datavion_fixture.Summary TO 'dv_metadata_reader'@'%';
CREATE TABLE CatalogItem00 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem01 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem02 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem03 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem04 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem05 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem06 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem07 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem08 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem09 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem10 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem11 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem12 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem13 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem14 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem15 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem16 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem17 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem18 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem19 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem20 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem21 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem22 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));
CREATE TABLE CatalogItem23 (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES Inventory (id));

CREATE PROCEDURE DescribeInventory(IN requested_id INT, OUT note VARCHAR(20)) SET note = 'synthetic';
CREATE FUNCTION ScorePlus(base_value INT, increment_by INT) RETURNS INT DETERMINISTIC NO SQL
RETURN base_value + increment_by;
CREATE TRIGGER NormalizeScore BEFORE INSERT ON Inventory FOR EACH ROW SET NEW.score = ABS(NEW.score);
GRANT EXECUTE ON PROCEDURE datavion_fixture.DescribeInventory TO 'dv_metadata_reader'@'%';
CREATE USER 'dv_routine_reader'@'%' IDENTIFIED BY 'synthetic-ci-routine';
GRANT REFERENCES, TRIGGER ON datavion_fixture.* TO 'dv_routine_reader'@'%';
GRANT SHOW_ROUTINE ON *.* TO 'dv_routine_reader'@'%';
