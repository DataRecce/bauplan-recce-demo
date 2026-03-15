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
        'followers_count', 'following_count',
        'user_engagement_score', 'composite_engagement_score',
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
            'followers_count', 'following_count',
            'user_engagement_score',
        ],
    )
):
    """
    Selects engagement metrics and computes a composite engagement score
    combining activity, interaction, and reach signals.

    | user_id | age | gender | country | ... | composite_engagement_score |
    |---------|-----|--------|---------|-----|----------------------------|
    | 927898  | 19  | Non-b  | Brazil  | ... | 45.3                       |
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
        ).alias('composite_engagement_score')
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
        ],
    )
):
    """
    Classifies users into engagement segments based on composite score percentiles.
    Segments: Power User (top 10%), Active (next 30%), Casual (next 40%), Dormant (bottom 20%).

    | user_id | age | gender | country | composite_engagement_score | engagement_segment |
    |---------|-----|--------|---------|----------------------------|--------------------|
    | 927898  | 19  | Non-b  | Brazil  | 85.3                       | Power User         |
    | 927901  | 60  | Male   | Brazil  | 12.1                       | Dormant            |
    """
    import polars as pl

    df = pl.from_arrow(features)

    p20 = df['composite_engagement_score'].quantile(0.20)
    p60 = df['composite_engagement_score'].quantile(0.60)
    p90 = df['composite_engagement_score'].quantile(0.90)

    df = df.with_columns(
        pl.when(pl.col('composite_engagement_score') >= p90)
        .then(pl.lit('Power User'))
        .when(pl.col('composite_engagement_score') >= p60)
        .then(pl.lit('Active'))
        .when(pl.col('composite_engagement_score') >= p20)
        .then(pl.lit('Casual'))
        .otherwise(pl.lit('Dormant'))
        .alias('engagement_segment')
    )

    return df.to_arrow()
