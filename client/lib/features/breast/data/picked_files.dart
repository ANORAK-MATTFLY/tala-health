import 'dart:io';

import 'package:file_selector/file_selector.dart';

import 'tala_api.dart';

/// Reads what the user picked or dropped. A folder stands for the images inside it, because exams are often exported
/// as one folder. Anything that cannot be read gives a message, never silence.
Future<List<UploadFile>> readPickedFiles(List<XFile> picked) async {
  final files = <XFile>[];
  for (final item in picked) {
    if (!FileSystemEntity.isDirectorySync(item.path)) {
      files.add(item);
      continue;
    }
    final name = _baseName(item.path);
    final List<XFile> inside;
    try {
      inside = [
        await for (final e in Directory(item.path).list(recursive: true, followLinks: false))
          if (e is File && !_baseName(e.path).startsWith('.')) XFile(e.path),
      ]..sort((a, b) => a.path.compareTo(b.path));
    } on FileSystemException {
      throw TalaApiException('Impossible de lire le dossier « $name ».');
    }
    if (inside.isEmpty) throw TalaApiException('Le dossier « $name » est vide.');
    files.addAll(inside);
  }
  // Checked before reading: a folder can hold gigabytes.
  if (files.length > TalaApi.maxImages) {
    throw TalaApiException('${files.length} fichiers reçus. Importez au plus ${TalaApi.maxImages} images à la fois.');
  }
  return [
    for (final f in files)
      UploadFile(
        _baseName(f.path),
        await f.readAsBytes().onError<FileSystemException>(
            (_, _) => throw TalaApiException('Impossible de lire le fichier « ${_baseName(f.path)} ».')),
      ),
  ];
}

String _baseName(String path) => path.split(Platform.isWindows ? RegExp(r'[\\/]') : '/').lastWhere((p) => p.isNotEmpty);
