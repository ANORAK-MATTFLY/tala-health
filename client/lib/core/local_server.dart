import 'dart:async';
import 'dart:convert';
import 'dart:ffi' show Abi;
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'hospital_server.dart';

/// The TALA server inside the installed app (packaging/tala_server.spec), running on this computer only.
/// It stops by itself when the app does.
class LocalServer extends ChangeNotifier {
  LocalServer(this.executable);

  final String executable;
  Process? _process;
  String? _url;
  String? _failure;

  /// Its address once it is ready; null before, and after it has stopped.
  String? get url => _url;

  /// Where it checks logins, when the hospital has a server; null when this computer has its own account.
  HospitalServer? get hospitalServer => _hospitalServer;
  HospitalServer? _hospitalServer;

  /// Stops it if it was started with another one: it is then to be started again.
  set hospitalServer(HospitalServer? value) {
    if (value == _hospitalServer) return;
    _hospitalServer = value;
    _failure = null;
    stop();
  }

  /// Why it is not running, for the user; null while starting or running.
  String? get failure => _failure;

  /// No account on this computer yet.
  bool setupNeeded = false;

  /// The packaged server; in development, `make run` in its place. Null when this computer cannot run it (Intel Macs:
  /// PyTorch no longer supports them): the app then needs a server elsewhere.
  static LocalServer? find() {
    final app = File(Platform.resolvedExecutable).parent.path;
    final path = switch (Abi.current()) {
      Abi.macosArm64 => '$app/../Resources/tala-server/tala-server',
      Abi.windowsX64 => '$app\\tala-server\\tala-server.exe',
      _ => null,
    };
    if (path != null && File(path).existsSync()) return LocalServer(path);
    return kDebugMode ? DevelopmentServer() : null;
  }

  /// Does nothing when it is already starting or running.
  Future<void> start() async {
    if (_process != null || _starting) return;
    _starting = true;
    _failure = null;
    notifyListeners();
    Directory? folder;
    try {
      folder = await Directory.systemTemp.createTemp('tala');
      final ready = File('${folder.path}${Platform.pathSeparator}ready.json');
      final hospital = _hospitalServer;
      final process = await Process.start(executable, [
        '--ready-file', ready.path, '--parent-pid', '$pid', //
        if (hospital != null) ...['--hospital-server', hospital.address, '--hospital-server-code', hospital.code],
      ]);
      if (hospital != _hospitalServer) {
        process.kill(); // changed at that very moment: notifyListeners, below, leads to another start
        return;
      }
      _process = process;
      unawaited(process.stdout.drain<void>());
      unawaited(process.stderr.drain<void>());
      unawaited(process.exitCode.then((_) => _stopped(process)));
      // Loading the model can take a minute or more the first time, while the antivirus reads the new files.
      while (identical(_process, process) && !await ready.exists()) {
        await Future<void>.delayed(const Duration(milliseconds: 200));
      }
      if (!identical(_process, process)) return; // stopped meanwhile: _stopped or stop() has said so
      final info = jsonDecode(await ready.readAsString()) as Map<String, dynamic>;
      setupNeeded = info['setup_needed'] as bool;
      _url = info['url'] as String;
    } on Exception catch (e) {
      debugPrint('TALA server: $e');
      final process = _process;
      _process = null;
      process?.kill();
      _failure = _message;
    } finally {
      _starting = false;
      try {
        await folder?.delete(recursive: true);
      } on FileSystemException catch (_) {}
      notifyListeners();
    }
  }

  bool _starting = false;
  static const _message = "Le moteur d'analyse n'a pas pu démarrer sur cet ordinateur, ou s'est arrêté.";

  void _stopped(Process process) {
    if (!identical(_process, process)) return; // we stopped it ourselves
    _process = null;
    _url = null;
    _failure = _message;
    notifyListeners();
  }

  /// Frees its memory (about 1 to 2 GB) when the app uses another server.
  void stop() {
    final process = _process;
    if (process == null) return;
    _process = null;
    _url = null;
    process.kill();
    notifyListeners();
  }
}

/// `make client-run`: the server started with `make run` stands in for the one inside the app, so that the settings offer
/// the same choice as the installed app. It is neither started nor stopped from here.
class DevelopmentServer extends LocalServer {
  DevelopmentServer([this.address = 'http://127.0.0.1:8000']) : super('');

  final String address;

  @override
  Future<void> start() async {
    if (_starting) return;
    _starting = true;
    _failure = null;
    notifyListeners();
    try {
      final res = await http.get(Uri.parse('$address/api/health')).timeout(const Duration(seconds: 5));
      if (res.statusCode == 200) _url = address;
    } on Exception catch (e) {
      debugPrint('make run: $e');
    }
    if (_url == null) _failure = "Développement : aucun serveur sur $address. Lancez « make run ».";
    _starting = false;
    notifyListeners();
  }

  @override
  void stop() {
    if (_url == null) return;
    _url = null;
    notifyListeners();
  }
}
