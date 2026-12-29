#include <sqlite3.h>
#include <cstdint>
#include <cstdio>

static int exec_sql(sqlite3 *db, const char *sql) {
    char *err = NULL;
    int rc = sqlite3_exec(db, sql, NULL, NULL, &err);
    if (rc != SQLITE_OK) {
        std::fprintf(stderr, "sqlite error: %s\n", err ? err : sqlite3_errmsg(db));
        sqlite3_free(err);
    }
    return rc;
}

int main(void) {
    sqlite3 *db = NULL;
    if (sqlite3_open(":memory:", &db) != SQLITE_OK) return 2;
    if (exec_sql(db, "CREATE TABLE items(id INTEGER PRIMARY KEY, name TEXT NOT NULL, score INTEGER NOT NULL);") != SQLITE_OK) return 3;
    if (exec_sql(db, "BEGIN;") != SQLITE_OK) return 4;

    sqlite3_stmt *insert = NULL;
    if (sqlite3_prepare_v2(db, "INSERT INTO items(id, name, score) VALUES (?, ?, ?);", -1, &insert, NULL) != SQLITE_OK) return 5;
    for (int i = 1; i <= 2000; ++i) {
        char name[32];
        std::snprintf(name, sizeof(name), "item-%04d", i);
        sqlite3_bind_int(insert, 1, i);
        sqlite3_bind_text(insert, 2, name, -1, SQLITE_TRANSIENT);
        sqlite3_bind_int(insert, 3, (i * 37) % 1000);
        if (sqlite3_step(insert) != SQLITE_DONE) return 6;
        sqlite3_reset(insert);
        sqlite3_clear_bindings(insert);
    }
    sqlite3_finalize(insert);
    if (exec_sql(db, "COMMIT;") != SQLITE_OK) return 7;
    if (exec_sql(db, "CREATE INDEX items_score ON items(score);") != SQLITE_OK) return 8;

    sqlite3_stmt *query = NULL;
    const char *sql =
        "SELECT count(*), sum(score), sum(length(name)), "
        "(SELECT count(*) FROM items WHERE score > 500) FROM items;";
    if (sqlite3_prepare_v2(db, sql, -1, &query, NULL) != SQLITE_OK) return 9;
    if (sqlite3_step(query) != SQLITE_ROW) return 10;
    sqlite3_int64 count = sqlite3_column_int64(query, 0);
    sqlite3_int64 score_sum = sqlite3_column_int64(query, 1);
    sqlite3_int64 name_sum = sqlite3_column_int64(query, 2);
    sqlite3_int64 high_score = sqlite3_column_int64(query, 3);
    sqlite3_finalize(query);
    sqlite3_close(db);
    std::printf("sqlite %lld %lld %lld %lld\n", (long long)count, (long long)score_sum,
                (long long)name_sum, (long long)high_score);
    return 0;
}
