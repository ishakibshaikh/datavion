-- Synthetic disposable MariaDB 11.4 database used only to generate a schema dump.
CREATE TABLE `Customer` (
    `id` INTEGER NOT NULL AUTO_INCREMENT,
    `email` VARCHAR(255) NOT NULL,
    PRIMARY KEY (`id`)
) ENGINE=InnoDB;
CREATE TABLE `Purchase` (
    `id` BIGINT NOT NULL,
    `customer_id` INTEGER,
    CONSTRAINT `purchase_customer_fk` FOREIGN KEY (`customer_id`)
        REFERENCES `Customer` (`id`)
) ENGINE=InnoDB;
CREATE VIEW `purchase_customers` AS SELECT p.id FROM `Purchase` p;
INSERT INTO `Customer` VALUES (1, 'never-copy-this-synthetic-row');
