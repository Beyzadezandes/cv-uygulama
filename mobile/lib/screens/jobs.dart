// İlanlar: filtre, arama, ilan detayı katmanı (arka plan kararır), seç / geç.
// Açılmış ilanlar listede soluk görünür.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../models.dart';
import '../region.dart';
import '../widgets/k_logo.dart';
import '../widgets/ui.dart';
import 'cvs.dart';
import 'home.dart';

class JobsScreen extends StatefulWidget {
  const JobsScreen({super.key, required this.home});
  final HomeScreenState home;

  @override
  State<JobsScreen> createState() => JobsScreenState();
}

class JobsScreenState extends State<JobsScreen> {
  String _filter = 'pending';
  String _query = '';
  String _region = 'all'; // all | tr | abroad
  String _city = '';
  bool _fetching = false;

  Future<void> _fetchNow() async {
    setState(() => _fetching = true);
    final messenger = ScaffoldMessenger.of(context);
    try {
      final message = await widget.home.widget.api.fetchJobsNow();
      await widget.home.refresh();
      messenger.showSnackBar(SnackBar(content: Text(message.isEmpty ? 'İlanlar güncellendi.' : message)));
      // Çekim sunucuda arka planda sürer: yeni ilanlar geldikçe listeyi birkaç kez yenile.
      for (final seconds in const [45, 120, 240]) {
        Future.delayed(Duration(seconds: seconds), () {
          if (mounted) widget.home.refresh();
        });
      }
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _fetching = false);
    }
  }

  static const filters = [('pending', 'Bekleyen'), ('picked', 'Seçtiklerim'), ('passed', 'Geçtiklerim'), ('all', 'Tümü')];

  @override
  Widget build(BuildContext context) {
    final home = widget.home;
    final q = _query.toLowerCase();
    final trJobs = home.jobs.where((j) => isTurkey(j.location)).toList();
    final cityCounts = <String, int>{};
    for (final j in trJobs) {
      final c = cityOf(j.location);
      if (c != null) cityCounts[c] = (cityCounts[c] ?? 0) + 1;
    }
    final cities = cityCounts.entries.toList()
      ..sort((a, b) => b.value != a.value ? b.value.compareTo(a.value) : a.key.compareTo(b.key));
    final regionCounts = {'all': home.jobs.length, 'tr': trJobs.length, 'abroad': home.jobs.length - trJobs.length};
    final list = home.jobs.where((j) {
      final inTr = isTurkey(j.location);
      if (_region == 'tr' && !inTr) return false;
      if (_region == 'abroad' && inTr) return false;
      if (_region == 'tr' && _city.isNotEmpty && cityOf(j.location) != _city) return false;
      final byFilter = switch (_filter) {
        'pending' => j.pick.isEmpty,
        'picked' => j.pick == 'picked',
        'passed' => j.pick == 'passed',
        _ => true,
      };
      return byFilter && (q.isEmpty || '${j.title} ${j.company} ${j.location}'.toLowerCase().contains(q));
    }).toList()
      ..sort((a, b) => (b.score ?? -1).compareTo(a.score ?? -1));

    return RefreshIndicator(
      onRefresh: home.refresh,
      child: CustomScrollView(slivers: [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          sliver: SliverList.list(children: [
            TextField(
              decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Başlık, şirket, şehir ara'),
              onChanged: (v) => setState(() => _query = v.trim()),
            ),
            const SizedBox(height: 8),
            SegmentedButton<String>(
              showSelectedIcon: false,
              segments: [
                for (final (id, label) in const [('all', 'Tümü'), ('tr', 'Türkiye'), ('abroad', 'Yurt dışı')])
                  ButtonSegment(value: id, label: Text('$label ${regionCounts[id]}')),
              ],
              selected: {_region},
              onSelectionChanged: (v) => setState(() {
                _region = v.first;
                if (_region != 'tr') _city = '';
              }),
            ),
            if (_region == 'tr') ...[
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: _city,
                isExpanded: true,
                decoration: const InputDecoration(prefixIcon: Icon(Icons.location_city_outlined), labelText: 'Şehir'),
                items: [
                  DropdownMenuItem(value: '', child: Text('Tüm şehirler (${trJobs.length})')),
                  for (final e in cities) DropdownMenuItem(value: e.key, child: Text('${e.key} (${e.value})')),
                ],
                onChanged: (v) => setState(() => _city = v ?? ''),
              ),
            ],
            const SizedBox(height: 8),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(children: [
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ActionChip(
                    avatar: _fetching
                        ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.refresh, size: 18),
                    label: const Text('Yeni ilan çek'),
                    onPressed: _fetching ? null : _fetchNow,
                  ),
                ),
                for (final (id, label) in filters)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(label),
                      selected: _filter == id,
                      onSelected: (_) => setState(() => _filter = id),
                    ),
                  ),
              ]),
            ),
            if (home.error != null) Padding(padding: const EdgeInsets.only(top: 8), child: ErrorBanner(message: home.error!, onRetry: home.refresh)),
          ]),
        ),
        if (home.loading && home.jobs.isEmpty)
          const SliverFillRemaining(child: Center(child: CircularProgressIndicator()))
        else if (list.isEmpty)
          SliverFillRemaining(
            hasScrollBody: false,
            child: Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Text(
                  home.jobs.isEmpty
                      ? 'Henüz ilan yok. Yukarıdaki "Yeni ilan çek" ile ilanları toplayın.'
                      : 'Bu filtrede ilan yok.',
                  textAlign: TextAlign.center,
                ),
              ),
            ),
          )
        else
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 110),
            sliver: SliverList.builder(
              itemCount: list.length,
              itemBuilder: (_, i) => RiseIn(index: i, child: JobTile(job: list[i], home: home)),
            ),
          ),
      ]),
    );
  }
}

Color scoreColor(int? score) {
  if (score == null) return Palette.slate.withValues(alpha: 0.35);
  if (score >= 75) return const Color(0xFF2E9E6E);
  if (score >= 50) return const Color(0xFFD49A2A);
  return const Color(0xFFC8664E);
}

class JobTile extends StatelessWidget {
  const JobTile({super.key, required this.job, required this.home});
  final Job job;
  final HomeScreenState home;

  @override
  Widget build(BuildContext context) {
    final seen = home.viewed.contains(job.id);
    return AnimatedOpacity(
      duration: const Duration(milliseconds: 300),
      opacity: seen ? 0.55 : 1,
      child: Card(
        margin: const EdgeInsets.only(bottom: 8),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => openJob(context, home, job),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(children: [
              _ScoreRing(score: job.score),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(job.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text(
                    [job.company, job.location].where((s) => s.isNotEmpty).join(' · '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 13, color: Palette.slate.withValues(alpha: 0.65)),
                  ),
                  if (job.expiry != 'active') ...[
                    const SizedBox(height: 4),
                    ExpiryTag(expiry: job.expiry),
                  ],
                ]),
              ),
              if (job.pick == 'picked') const Icon(Icons.bookmark, color: Palette.aqua),
              if (job.pick == 'passed') Icon(Icons.do_not_disturb_on_outlined, color: Palette.slate.withValues(alpha: 0.4)),
            ]),
          ),
        ),
      ),
    );
  }
}

class _ScoreRing extends StatelessWidget {
  const _ScoreRing({required this.score});
  final int? score;

  @override
  Widget build(BuildContext context) {
    final color = scoreColor(score);
    return SizedBox.square(
      dimension: 44,
      child: Stack(alignment: Alignment.center, children: [
        TweenAnimationBuilder<double>(
          tween: Tween(begin: 0, end: (score ?? 0) / 100),
          duration: const Duration(milliseconds: 800),
          curve: Curves.easeOutCubic,
          builder: (_, v, __) => CircularProgressIndicator(
            value: v,
            strokeWidth: 4,
            color: color,
            backgroundColor: color.withValues(alpha: 0.15),
          ),
        ),
        Text(score == null ? '–' : '$score', style: TextStyle(fontWeight: FontWeight.w800, color: color)),
      ]),
    );
  }
}

/// İlan detayı katmanı: arka plan kararıp bulanıklaşır, Geri tuşu ya da aşağı kaydırma kapatır.
Future<void> openJob(BuildContext context, HomeScreenState home, Job job) async {
  home.markViewed(job.id);
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    barrierColor: Palette.slate.withValues(alpha: 0.45),
    builder: (_) => _JobSheet(home: home, jobId: job.id),
  );
}

class _JobSheet extends StatefulWidget {
  const _JobSheet({required this.home, required this.jobId});
  final HomeScreenState home;
  final String jobId;

  @override
  State<_JobSheet> createState() => _JobSheetState();
}

class _JobSheetState extends State<_JobSheet> {
  bool _busy = false;
  String? _error;
  bool _showTr = false;
  bool _translating = false;

  Future<void> _toggleTranslation() async {
    if (_showTr || job.descriptionTr.isNotEmpty) {
      setState(() => _showTr = !_showTr);
      return;
    }
    setState(() {
      _translating = true;
      _error = null;
    });
    try {
      final (title, description) = await widget.home.widget.api.translate(job.id);
      widget.home.updateJob(job.copyWith(titleTr: title, descriptionTr: description));
      if (mounted) setState(() => _showTr = true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _translating = false);
    }
  }

  Job get job => widget.home.jobs.firstWhere((j) => j.id == widget.jobId);

  Future<void> _pick(String decision) async {
    final next = job.pick == decision ? '' : decision;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = await widget.home.widget.api.pick(job.id, next);
      HapticFeedback.mediumImpact();
      widget.home.updateJob(job.copyWith(pick: updated.pick));
      if (mounted) setState(() {});
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final j = job;
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      minChildSize: 0.4,
      maxChildSize: 0.95,
      builder: (context, scroll) => ListView(
        controller: scroll,
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
        children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            _ScoreRing(score: j.score),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(_showTr && j.titleTr.isNotEmpty ? j.titleTr : j.title, style: theme.textTheme.titleLarge),
                Text([j.company, j.location, j.source].where((s) => s.isNotEmpty).join(' · '),
                    style: TextStyle(color: Palette.slate.withValues(alpha: 0.65))),
              ]),
            ),
          ]),
          if (j.expiry != 'active') ...[
            const SizedBox(height: 10),
            Row(children: [
              ExpiryTag(expiry: j.expiry),
              const SizedBox(width: 8),
              Expanded(
                child: Text(j.expiryNote,
                    style: TextStyle(fontSize: 12.5, color: Palette.slate.withValues(alpha: 0.7))),
              ),
            ]),
          ],
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: FilledButton.tonalIcon(
                onPressed: _busy ? null : () => _pick('picked'),
                icon: Icon(j.pick == 'picked' ? Icons.bookmark : Icons.bookmark_border),
                label: Text(j.pick == 'picked' ? 'Seçildi' : 'Seç'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _busy ? null : () => _pick('passed'),
                icon: const Icon(Icons.do_not_disturb_on_outlined),
                label: Text(j.pick == 'passed' ? 'Geçildi' : 'Geç'),
              ),
            ),
          ]),
          const SizedBox(height: 8),
          FilledButton.icon(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(
              builder: (_) => TailorScreen(api: widget.home.widget.api, job: j, onSaved: widget.home.refresh),
            )),
            icon: const Icon(Icons.auto_awesome),
            label: const Text('İlana özel CV yaz'),
          ),
          if (j.applyUrl.startsWith('https://') || j.applyUrl.startsWith('http://'))
            TextButton.icon(
              onPressed: () => launchUrl(Uri.parse(j.applyUrl), mode: LaunchMode.externalApplication),
              icon: const Icon(Icons.open_in_new, size: 18),
              label: const Text('İlan sayfasını aç'),
            ),
          if (_error != null) ...[const SizedBox(height: 8), ErrorBanner(message: _error!)],
          if (j.fitSummary.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Değerlendirme', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text(j.fitSummary),
          ],
          if (j.matched.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Eşleşen yetkinlikler', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final s in j.matched) Chip(label: Text(s), backgroundColor: Palette.ice, visualDensity: VisualDensity.compact),
            ]),
          ],
          if (j.gaps.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text('Eksik görünenler', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final s in j.gaps)
                Chip(label: Text(s), backgroundColor: const Color(0xFFFBEDE7), visualDensity: VisualDensity.compact),
            ]),
          ],
          if (j.description.isNotEmpty) ...[
            const SizedBox(height: 16),
            Row(children: [
              Expanded(
                child: Text(_showTr ? 'İlan metni (Türkçe)' : 'İlan metni', style: theme.textTheme.titleMedium),
              ),
              if (!looksTurkish('${j.title} ${j.description}') || j.descriptionTr.isNotEmpty)
                TextButton.icon(
                  onPressed: _translating ? null : _toggleTranslation,
                  icon: _translating
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.translate, size: 18),
                  label: Text(_translating ? 'Çevriliyor…' : (_showTr ? 'Orijinali göster' : 'Türkçeye çevir')),
                ),
            ]),
            const SizedBox(height: 4),
            SelectableText(_showTr && j.descriptionTr.isNotEmpty ? j.descriptionTr : plainText(j.description),
                style: const TextStyle(height: 1.45)),
          ],
        ],
      ),
    );
  }
}

/// Süresi geçmiş / eski ilan etiketi.
class ExpiryTag extends StatelessWidget {
  const ExpiryTag({super.key, required this.expiry});
  final String expiry;

  @override
  Widget build(BuildContext context) {
    final expired = expiry == 'expired';
    final color = expired ? const Color(0xFFC8664E) : const Color(0xFFD49A2A);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Text(expired ? 'Süresi geçmiş' : 'Eski olabilir',
          style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: color)),
    );
  }
}

/// Metin Türkçe mi? (Türkçeye özgü harf oranı ve sık sözcüklerle kaba tahmin.)
bool looksTurkish(String text) {
  final sample = text.length > 1500 ? text.substring(0, 1500).toLowerCase() : text.toLowerCase();
  if (sample.trim().isEmpty) return true;
  final letters = RegExp(r'[a-zçğıöşü]').allMatches(sample).length;
  final special = RegExp(r'[çğış]').allMatches(sample).length;
  final words = RegExp(r'(?:^|\s)(ve|bir|için|ile|olarak|deneyim|aranıyor|sahip|olan)(?=[\s,.;:]|$)')
      .allMatches(sample)
      .length;
  return special / (letters == 0 ? 1 : letters) > 0.012 || words >= 3;
}

/// HTML ilan metnini okunur düz metne çevirir.
String plainText(String raw) {
  if (!raw.contains('<')) return raw;
  return raw
      .replaceAll(RegExp(r'<\s*br\s*/?>', caseSensitive: false), '\n')
      .replaceAll(RegExp(r'</\s*(p|div|li|h[1-6])\s*>', caseSensitive: false), '\n')
      .replaceAll(RegExp(r'<li[^>]*>', caseSensitive: false), '• ')
      .replaceAll(RegExp(r'<[^>]+>'), '')
      .replaceAll('&nbsp;', ' ')
      .replaceAll('&amp;', '&')
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('&#39;', "'")
      .replaceAll('&quot;', '"')
      .replaceAll(RegExp(r'\n{3,}'), '\n\n')
      .trim();
}

