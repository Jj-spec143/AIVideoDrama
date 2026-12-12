import 'package:sqflite_common/sqlite_api.dart';

import 'platform_database_stub.dart'
    if (dart.library.html) 'platform_database_web.dart'
    if (dart.library.io) 'platform_database_io.dart' as platform;

Future<Database> openPlatformOutboxDatabase({DatabaseFactory? factoryOverride}) =>
    platform.openPlatformOutboxDatabase(factoryOverride: factoryOverride);
