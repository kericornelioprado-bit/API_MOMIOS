from google.cloud import bigquery
from google.api_core.exceptions import Conflict

def init_bigquery(project_id: str, dataset_id: str = "odds"):
    client = bigquery.Client(project=project_id)
    dataset_ref = bigquery.DatasetReference(project_id, dataset_id)
    
    # 1. Crear Dataset
    dataset = bigquery.Dataset(dataset_ref)
    dataset.location = "US" # O la región que prefieras
    try:
        dataset = client.create_dataset(dataset, timeout=30)
        print(f"Dataset {dataset_id} creado.")
    except Conflict:
        print(f"Dataset {dataset_id} ya existe.")

    # 2. Definir esquemas
    raw_schema = [
        bigquery.SchemaField("snapshot_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("scraped_at", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("sportsbook", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("sport", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("event_name_raw", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("market_type", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("selection_raw", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("odds_american", "INT64"),
        bigquery.SchemaField("odds_decimal", "FLOAT64"),
        bigquery.SchemaField("line", "FLOAT64"),
        bigquery.SchemaField("player_name_raw", "STRING"),
        bigquery.SchemaField("stat_type_raw", "STRING"),
        bigquery.SchemaField("metadata_json", "STRING"),
    ]

    quarantine_schema = [
        bigquery.SchemaField("snapshot_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("scraped_at", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("sportsbook", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("raw_data_json", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("rejection_reason", "STRING", mode="REQUIRED"),
    ]

    # 3. Crear Tablas
    # raw_snapshots - Particionada por scraped_at
    raw_table_id = f"{project_id}.{dataset_id}.raw_snapshots"
    raw_table = bigquery.Table(raw_table_id, schema=raw_schema)
    raw_table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="scraped_at"
    )
    raw_table.clustering_fields = ["sportsbook", "sport"]
    
    try:
        client.create_table(raw_table)
        print("Tabla raw_snapshots creada con particionado y clustering.")
    except Conflict:
        print("Tabla raw_snapshots ya existe.")

    # quarantine
    quar_table_id = f"{project_id}.{dataset_id}.quarantine"
    quar_table = bigquery.Table(quar_table_id, schema=quarantine_schema)
    quar_table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="scraped_at"
    )
    try:
        client.create_table(quar_table)
        print("Tabla quarantine creada.")
    except Conflict:
        print("Tabla quarantine ya existe.")

if __name__ == "__main__":
    init_bigquery("oracle-nba")
