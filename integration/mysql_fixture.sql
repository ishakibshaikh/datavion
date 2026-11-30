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
