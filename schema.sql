CREATE DATABASE IF NOT EXISTS logbot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE logbot;

CREATE TABLE IF NOT EXISTS logs (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    guild_id    BIGINT       NOT NULL,
    event_type  VARCHAR(60)  NOT NULL,
    user_id     BIGINT,
    user_tag    VARCHAR(100),
    target_id   BIGINT,
    target_tag  VARCHAR(100),
    channel_id  BIGINT,
    channel_name VARCHAR(100),
    content_before TEXT,
    content_after  TEXT,
    extra       JSON,
    created_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),

    INDEX idx_guild   (guild_id),
    INDEX idx_user    (user_id),
    INDEX idx_event   (event_type),
    INDEX idx_date    (created_at),
    INDEX idx_channel (channel_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
