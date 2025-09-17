"""Application configuration for DB and table names."""

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "123456",
    "database": "gym_manager",  # Make sure you've created this with the provided SQL
    "pool_name": "gym_pool",
    "pool_size": 5,
}

# Map table names here in case your schema uses slightly different names.
TABLES = {
    "members": "members",
    "trainers": "trainers",
    "trainer_assignment": "trainer_assignment",  # change to 'trainerassignment' if needed
    "workout_plans": "workout_plans",           # change to 'workoutplans' if needed
    "plan_subscription": "workout_plan_subscription",
    "transactions": "transactions",
    "attendance": "attendance",
}
