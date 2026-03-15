# ABOUTME: Pipeline models for segmenting Instagram users by engagement level.
# ABOUTME: Computes engagement features and classifies users into marketing segments.
import bauplan


# ============================================================================
# Stage 1: Compute engagement features per user
# ============================================================================

@bauplan.model(
    materialization_strategy='REPLACE',
    columns=[
        'user_id', 'age', 'gender', 'country', 'income_level',
        'daily_active_minutes_instagram', 'sessions_per_day',
        'posts_created_per_week', 'likes_given_per_day',
        'comments_written_per_day', 'dms_sent_per_week',
        'dms_received_per_week', 'average_session_length_minutes',
        'followers_count', 'following_count',
        'user_engagement_score', 'composite_engagement_score',
        'activity_rate', 'dm_send_receive_ratio',
    ],
)
@bauplan.python('3.11', pip={'polars': '1.15.0'})
def engagement_features(
    data=bauplan.Model(
        'instagram_engagement_data',
        columns=[
            'user_id', 'age', 'gender', 'country', 'income_level',
            'daily_active_minutes_instagram', 'sessions_per_day',
            'posts_created_per_week', 'likes_given_per_day',
            'comments_written_per_day', 'dms_sent_per_week',
            'dms_received_per_week', 'average_session_length_minutes',
            'followers_count', 'following_count',
            'user_engagement_score',
        ],
    )
):
    """
    Computes engagement features including composite score and bot detection
    signals (activity rate per minute, DM send/receive ratio).

    | user_id | age | gender | country | ... | composite_engagement_score | activity_rate | dm_send_receive_ratio |
    |---------|-----|--------|---------|-----|---------------------------|---------------|-----------------------|
    | 927898  | 19  | Non-b  | Brazil  | ... | 45.3                      | 1.2           | 1.5                   |
    """
    import polars as pl

    df = pl.from_arrow(data)

    df = df.with_columns(
        (
            pl.col('daily_active_minutes_instagram') * 0.25
            + pl.col('sessions_per_day') * 2.0
            + pl.col('posts_created_per_week') * 3.0
            + pl.col('likes_given_per_day') * 1.0
            + pl.col('comments_written_per_day') * 2.0
            + pl.col('dms_sent_per_week') * 0.5
        ).alias('composite_engagement_score'),
        # Actions per minute of active time
        (
            (pl.col('likes_given_per_day') + pl.col('comments_written_per_day'))
            / pl.col('average_session_length_minutes').clip(lower_bound=1.0)
        ).alias('activity_rate'),
        # DM send-to-receive ratio (high ratio = mostly sending, not receiving)
        (
            pl.col('dms_sent_per_week')
            / pl.col('dms_received_per_week').clip(lower_bound=1)
        ).alias('dm_send_receive_ratio'),
    )

    return df.to_arrow()


# ============================================================================
# Stage 2: Classify users into engagement segments
# ============================================================================

@bauplan.model(
    materialization_strategy='REPLACE',
    columns=[
        'user_id', 'age', 'gender', 'country', 'income_level',
        'composite_engagement_score', 'user_engagement_score',
        'daily_active_minutes_instagram', 'sessions_per_day',
        'followers_count', 'following_count',
        'engagement_segment',
    ],
)
@bauplan.python('3.11', pip={'polars': '1.15.0'})
def user_engagement_segments(
    features=bauplan.Model(
        'engagement_features',
        columns=[
            'user_id', 'age', 'gender', 'country', 'income_level',
            'composite_engagement_score', 'user_engagement_score',
            'daily_active_minutes_instagram', 'sessions_per_day',
            'followers_count', 'following_count',
            'activity_rate', 'dm_send_receive_ratio',
            'posts_created_per_week',
        ],
    )
):
    """
    Classifies users into engagement segments. Bot-like users are identified first
    by abnormal activity patterns, then remaining users are segmented by engagement
    percentiles: Power User (top 10%), Active (next 30%), Casual (next 40%), Dormant (bottom 20%).

    | user_id | age | gender | country | composite_engagement_score | engagement_segment |
    |---------|-----|--------|---------|----------------------------|--------------------|
    | 927898  | 19  | Non-b  | Brazil  | 85.3                       | Power User         |
    | 100234  | 25  | Male   | India   | 620.0                      | Bot                |
    """
    import polars as pl

    df = pl.from_arrow(features)

    # Bot detection: flag users meeting 2+ of 3 signals
    activity_rate_threshold = df['activity_rate'].quantile(0.95)
    dm_ratio_threshold = df['dm_send_receive_ratio'].quantile(0.95)
    posts_threshold = df['posts_created_per_week'].quantile(0.95)

    df = df.with_columns(
        (
            (pl.col('activity_rate') > activity_rate_threshold).cast(pl.Int8)
            + (pl.col('dm_send_receive_ratio') > dm_ratio_threshold).cast(pl.Int8)
            + (pl.col('posts_created_per_week') > posts_threshold).cast(pl.Int8)
        ).alias('bot_signal_count')
    )

    is_bot = pl.col('bot_signal_count') >= 2

    # Compute percentiles on non-bot users only
    non_bot_scores = df.filter(~is_bot)['composite_engagement_score']
    p20 = non_bot_scores.quantile(0.20)
    p60 = non_bot_scores.quantile(0.60)
    p90 = non_bot_scores.quantile(0.90)

    df = df.with_columns(
        pl.when(is_bot)
        .then(pl.lit('Bot'))
        .when(pl.col('composite_engagement_score') >= p90)
        .then(pl.lit('Power User'))
        .when(pl.col('composite_engagement_score') >= p60)
        .then(pl.lit('Active'))
        .when(pl.col('composite_engagement_score') >= p20)
        .then(pl.lit('Casual'))
        .otherwise(pl.lit('Dormant'))
        .alias('engagement_segment')
    ).drop('bot_signal_count', 'activity_rate', 'dm_send_receive_ratio', 'posts_created_per_week')

    return df.to_arrow()
