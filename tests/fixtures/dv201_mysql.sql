CREATE DATABASE `Retail`;
CREATE DATABASE `Lab`;
USE `Retail`;
CREATE TABLE `Order` (
  `id` int AUTO_INCREMENT, `region` varchar(8) NOT NULL,
  `total` decimal(9,2) DEFAULT 0, PRIMARY KEY (`id`, `region`)
) ENGINE=InnoDB;
CREATE TABLE `Line.Item` (`id` int, `region` varchar(8));
ALTER TABLE `Line.Item` ADD CONSTRAINT `line_order` FOREIGN KEY (`id`, `region`)
  REFERENCES `Order` (`id`, `region`) ON DELETE CASCADE;
CREATE VIEW `Lines` AS SELECT * FROM `Line.Item`;
DELIMITER //
CREATE PROCEDURE `refresh`(IN target int) BEGIN
  SELECT 'ignored; FROM fake'; SELECT * FROM `Retail`.`Order`;
END//
CREATE TRIGGER `guard` BEFORE INSERT ON `Order` FOR EACH ROW BEGIN SET @x = 'ok;'; END//
DELIMITER $$
CREATE FUNCTION `constant`(value int) RETURNS int BEGIN RETURN value; END$$
DELIMITER ;
CREATE TABLE `Lab`.`Order` (id int);
CREATE VIEW `Missing` AS SELECT * FROM `Lab`.`missing`;
CREATE EVENT `outside_subset` ON SCHEDULE EVERY 1 DAY DO SELECT 1;
CREATE TABLE `unfinished`(
