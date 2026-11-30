-- Synthetic MySQL-style commerce schema. Backticks include reserved identifiers.
CREATE TABLE `shop`.`Customer` (`id` integer PRIMARY KEY);
CREATE TABLE `shop`.`Category` (`id` integer PRIMARY KEY);
CREATE TABLE `shop`.`Product` (
    `id` integer PRIMARY KEY,
    `category_id` integer REFERENCES `shop`.`Category`(id),
    `sku` varchar(30) UNIQUE NOT NULL
);
CREATE TABLE `shop`.`Inventory` (
    `product_id` integer PRIMARY KEY REFERENCES `shop`.`Product`(id),
    `quantity` integer DEFAULT 0 CHECK (quantity >= 0)
);
CREATE TABLE `shop`.`Order` (
    `id` integer PRIMARY KEY,
    `customer_id` integer REFERENCES `shop`.`Customer`(id)
);
CREATE TABLE `shop`.`OrderItem` (
    `order_id` integer REFERENCES `shop`.`Order`(id),
    `product_id` integer REFERENCES `shop`.`Product`(id)
);
CREATE TABLE `shop`.`Payment` (`id` integer PRIMARY KEY, `order_id` integer REFERENCES `shop`.`Order`(id));
CREATE TABLE `shop`.`Shipment` (`id` integer PRIMARY KEY, `order_id` integer REFERENCES `shop`.`Order`(id));
CREATE TABLE `shop`.`Return` (`id` integer PRIMARY KEY, `order_id` integer REFERENCES `shop`.`Order`(id));
CREATE TABLE `shop`.`Refund` (
    `id` integer PRIMARY KEY,
    `return_id` integer REFERENCES `shop`.`Return`(id),
    `payment_id` integer REFERENCES `shop`.`Payment`(id)
);
CREATE VIEW `shop`.`PendingShipment` AS SELECT id FROM `shop`.`Shipment`;
