import 'package:sqflite_common/sqlite_api.dart';
import 'package:sqflite_common_ffi_web/sqflite_ffi_web.dart';

/// Opens the browser's durable SQLite database.
///
/// sqflite_common_ffi_web persists the database image in IndexedDB and runs
/// SQLite in a shared worker. The database name is scoped to the current
/// browser origin; it is not shared with native application storage.
Future<Database> openPlatformOutboxDatabase({
  DatabaseFactory? factoryOverride,
}) =>
    (factoryOverride ?? databaseFactoryFfiWeb)
        .openDatabase('ai_drama_sync.sqlite');
