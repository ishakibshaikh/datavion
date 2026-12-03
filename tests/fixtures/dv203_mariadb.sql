-- Synthetic MariaDB schema-only export; SQL is data, never executed.
CREATE DATABASE `shop`;
USE `shop`;
CREATE TABLE `Customer` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `email` VARCHAR(255) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email_uq` (`email`)
) ENGINE=InnoDB;
CREATE TABLE `Purchase` (
  `id` BIGINT NOT NULL,
  `customer_id` INT,
  CONSTRAINT `purchase_customer_fk` FOREIGN KEY (`customer_id`) REFERENCES `Customer` (`id`)
) ENGINE=InnoDB;
CREATE VIEW `purchase_customers` AS SELECT p.id FROM `Purchase` p JOIN `Customer` c ON c.id=p.customer_id;
