CREATE TABLE `ag_books` (
	`id` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`title` text NOT NULL,
	`page` integer DEFAULT 1 NOT NULL,
	`bytes` integer NOT NULL,
	`created` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `ag_books_owner` ON `ag_books` (`owner`,`created`);--> statement-breakpoint
CREATE TABLE `ag_exams` (
	`id` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`title` text NOT NULL,
	`paper` text NOT NULL,
	`answers` text DEFAULT '{}' NOT NULL,
	`outcome` text,
	`created` integer NOT NULL,
	`deadline` integer
);
--> statement-breakpoint
CREATE INDEX `ag_exams_owner` ON `ag_exams` (`owner`,`created`);--> statement-breakpoint
CREATE TABLE `ag_threads` (
	`id` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`book` text NOT NULL,
	`title` text NOT NULL,
	`revision` integer DEFAULT 0 NOT NULL,
	`created` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `ag_threads_owner_book` ON `ag_threads` (`owner`,`book`,`created`);--> statement-breakpoint
CREATE TABLE `ag_turns` (
	`id` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`thread` text NOT NULL,
	`question` text NOT NULL,
	`answer` text NOT NULL,
	`page` integer NOT NULL,
	`created` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `ag_turns_owner_thread` ON `ag_turns` (`owner`,`thread`,`created`);