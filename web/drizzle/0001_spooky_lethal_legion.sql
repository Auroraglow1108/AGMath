CREATE TABLE `ag_account_claims` (
	`legacy` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`created` integer NOT NULL
);
--> statement-breakpoint
CREATE TABLE `ag_auth_limits` (
	`bucket` text PRIMARY KEY NOT NULL,
	`count` integer NOT NULL,
	`expires` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `ag_auth_limits_expires` ON `ag_auth_limits` (`expires`);--> statement-breakpoint
CREATE TABLE `ag_email_sessions` (
	`digest` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`email` text NOT NULL,
	`expires` integer NOT NULL
);
--> statement-breakpoint
CREATE INDEX `ag_email_sessions_expires` ON `ag_email_sessions` (`expires`);