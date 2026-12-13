import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import type { DownloadOptionsState } from '@/lib/downloadOptions';

const selectClass =
  'border-white/10 bg-white/[0.04] flex h-9 w-full rounded-lg border px-3 text-sm shadow-sm transition-colors focus:border-violet-400/50 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50';

export type SectionKey = 'format' | 'audio' | 'playlist' | 'subs' | 'meta' | 'sponsor' | 'net';

type Props = {
  value: DownloadOptionsState;
  onChange: (next: DownloadOptionsState) => void;
  sections?: SectionKey[];
};

function patch<K extends keyof DownloadOptionsState>(
  value: DownloadOptionsState,
  onChange: Props['onChange'],
  key: K,
  v: DownloadOptionsState[K],
) {
  onChange({ ...value, [key]: v });
}

function Check({
  id,
  checked,
  onChange,
  label,
}: {
  id: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <Checkbox id={id} checked={checked} onCheckedChange={(v) => onChange(v === true)} />
      <Label htmlFor={id} className="font-normal text-zinc-300">
        {label}
      </Label>
    </div>
  );
}

export function DownloadOptionsForm({ value, onChange, sections }: Props) {
  const p = <K extends keyof DownloadOptionsState>(key: K, v: DownloadOptionsState[K]) =>
    patch(value, onChange, key, v);
  const show = (key: SectionKey) => !sections || sections.includes(key);

  return (
    <Accordion
      type="multiple"
      className="w-full"
      defaultValue={sections ? [...sections] : ['format', 'playlist']}
    >
      {show('format') ? (
        <AccordionItem value="format" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">
            Format & output
          </AccordionTrigger>
          <AccordionContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="fmt-preset">Quality preset</Label>
              <select
                id="fmt-preset"
                className={selectClass}
                value={value.formatPreset}
                onChange={(e) => p('formatPreset', e.target.value as DownloadOptionsState['formatPreset'])}
              >
                <option value="best">Best (video + audio)</option>
                <option value="best_1080">Best up to 1080p</option>
                <option value="best_720">Best up to 720p</option>
                <option value="best_480">Best up to 480p</option>
                <option value="audio">Audio only (no remux)</option>
                <option value="custom">Custom format string</option>
              </select>
            </div>
            {value.formatPreset === 'custom' ? (
              <div className="space-y-2">
                <Label htmlFor="fmt-custom">Custom -f string</Label>
                <Input
                  id="fmt-custom"
                  className="font-mono text-xs"
                  placeholder="bv*+ba/b"
                  value={value.formatCustom}
                  onChange={(e) => p('formatCustom', e.target.value)}
                />
                <p className="text-xs text-zinc-500">
                  Server allowlists options only — the output directory is always fixed.
                </p>
              </div>
            ) : null}
            <div className="space-y-2">
              <Label htmlFor="merge-fmt">Merge container (when video + audio merge)</Label>
              <select
                id="merge-fmt"
                className={selectClass}
                value={value.mergeOutputFormat}
                onChange={(e) =>
                  p('mergeOutputFormat', e.target.value as DownloadOptionsState['mergeOutputFormat'])
                }
              >
                <option value="">(default)</option>
                <option value="mp4">mp4</option>
                <option value="mkv">mkv</option>
                <option value="webm">webm</option>
                <option value="mov">mov</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-4">
              <Check
                id="pref-free"
                checked={value.preferFreeFormats}
                onChange={(v) => p('preferFreeFormats', v)}
                label="Prefer free formats"
              />
              <Check
                id="restrict-fn"
                checked={value.restrictFilenames}
                onChange={(v) => p('restrictFilenames', v)}
                label="Restrict filenames"
              />
            </div>
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('audio') ? (
        <AccordionItem value="audio" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">
            Audio extraction
          </AccordionTrigger>
          <AccordionContent className="space-y-4">
            <Check
              id="extract-audio"
              checked={value.extractAudio}
              onChange={(v) => p('extractAudio', v)}
              label="Extract audio with FFmpeg after download"
            />
            {value.extractAudio ? (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="audio-codec">Audio codec</Label>
                  <select
                    id="audio-codec"
                    className={selectClass}
                    value={value.audioCodec}
                    onChange={(e) => p('audioCodec', e.target.value)}
                  >
                    <option value="mp3">mp3</option>
                    <option value="m4a">m4a</option>
                    <option value="opus">opus</option>
                    <option value="vorbis">vorbis</option>
                    <option value="wav">wav</option>
                    <option value="flac">flac</option>
                    <option value="alac">alac</option>
                    <option value="aac">aac</option>
                    <option value="best">best</option>
                  </select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="audio-q">Quality (kbps for mp3)</Label>
                  <Input
                    id="audio-q"
                    value={value.audioQuality}
                    onChange={(e) => p('audioQuality', e.target.value)}
                    className="font-mono text-xs"
                  />
                </div>
              </div>
            ) : (
              <p className="text-xs text-zinc-500">
                Tip: for a playlist rip, "Audio only (no remux)" is faster and keeps the native codec.
              </p>
            )}
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('playlist') ? (
        <AccordionItem value="playlist" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">Playlist</AccordionTrigger>
          <AccordionContent className="space-y-4">
            <Check
              id="no-pl"
              checked={value.noplaylist}
              onChange={(v) => p('noplaylist', v)}
              label="Download single video only (ignore playlist)"
            />
            <div className="space-y-2">
              <Label htmlFor="pl-items">Playlist items</Label>
              <Input
                id="pl-items"
                placeholder="e.g. 1:10,15,18:24"
                value={value.playlistItems}
                onChange={(e) => p('playlistItems', e.target.value)}
                className="font-mono text-xs"
              />
            </div>
            <Separator className="bg-white/10" />
            <Check
              id="dl-archive"
              checked={value.useDownloadArchive}
              onChange={(v) => p('useDownloadArchive', v)}
              label="Skip items already downloaded (archive file)"
            />
            <p className="text-xs text-zinc-500">
              The archive lives beside your downloads and stops a playlist re-run from fetching the
              same video twice.
            </p>
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('subs') ? (
        <AccordionItem value="subs" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">Subtitles</AccordionTrigger>
          <AccordionContent className="space-y-4">
            <div className="flex flex-wrap gap-4">
              <Check
                id="wsub"
                checked={value.writesubtitles}
                onChange={(v) => p('writesubtitles', v)}
                label="Write subtitles"
              />
              <Check
                id="wasub"
                checked={value.writeautomaticsub}
                onChange={(v) => p('writeautomaticsub', v)}
                label="Auto captions"
              />
              <Check
                id="embsub"
                checked={value.embedsubtitles}
                onChange={(v) => p('embedsubtitles', v)}
                label="Embed in video"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sub-lang">Subtitle languages</Label>
              <Input
                id="sub-lang"
                placeholder="en.*,ja"
                value={value.subtitleslangs}
                onChange={(e) => p('subtitleslangs', e.target.value)}
                className="font-mono text-xs"
              />
            </div>
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('meta') ? (
        <AccordionItem value="meta" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">
            Thumbnails & metadata
          </AccordionTrigger>
          <AccordionContent className="space-y-3">
            <div className="flex flex-wrap gap-4">
              <Check
                id="wthumb"
                checked={value.writethumbnail}
                onChange={(v) => p('writethumbnail', v)}
                label="Thumbnail file"
              />
              <Check
                id="emthumb"
                checked={value.embedthumbnail}
                onChange={(v) => p('embedthumbnail', v)}
                label="Embed thumbnail"
              />
              <Check
                id="wjson"
                checked={value.writeinfojson}
                onChange={(v) => p('writeinfojson', v)}
                label="info.json"
              />
              <Check
                id="wdesc"
                checked={value.writedescription}
                onChange={(v) => p('writedescription', v)}
                label="Description file"
              />
            </div>
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('sponsor') ? (
        <AccordionItem value="sponsor" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">SponsorBlock</AccordionTrigger>
          <AccordionContent className="space-y-4">
            <Check
              id="no-sb"
              checked={value.noSponsorblock}
              onChange={(v) => p('noSponsorblock', v)}
              label="Disable SponsorBlock entirely"
            />
            <div className="space-y-2">
              <Label htmlFor="sb-remove">Remove categories</Label>
              <Textarea
                id="sb-remove"
                className="min-h-[72px] font-mono text-xs"
                placeholder="default  or  sponsor,intro,outro"
                value={value.sponsorblockRemove}
                onChange={(e) => p('sponsorblockRemove', e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sb-mark">Mark categories (chapters)</Label>
              <Input
                id="sb-mark"
                className="font-mono text-xs"
                placeholder="all,-preview"
                value={value.sponsorblockMark}
                onChange={(e) => p('sponsorblockMark', e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sb-chap">Chapter title template (optional)</Label>
              <Input
                id="sb-chap"
                className="font-mono text-xs"
                value={value.sponsorblockChapterTitle}
                onChange={(e) => p('sponsorblockChapterTitle', e.target.value)}
              />
            </div>
          </AccordionContent>
        </AccordionItem>
      ) : null}

      {show('net') ? (
        <AccordionItem value="net" className="border-white/10">
          <AccordionTrigger className="text-sm font-medium hover:no-underline">Network & geo</AccordionTrigger>
          <AccordionContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="proxy">Proxy URL</Label>
              <Input
                id="proxy"
                type="url"
                placeholder="http://host:port"
                className="font-mono text-xs"
                value={value.proxy}
                onChange={(e) => p('proxy', e.target.value)}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="sock-to">Socket timeout (s)</Label>
                <Input
                  id="sock-to"
                  inputMode="numeric"
                  value={value.socketTimeout}
                  onChange={(e) => p('socketTimeout', e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="retries">Retries</Label>
                <Input
                  id="retries"
                  inputMode="numeric"
                  value={value.retries}
                  onChange={(e) => p('retries', e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="frag-ret">Fragment retries</Label>
                <Input
                  id="frag-ret"
                  inputMode="numeric"
                  value={value.fragmentRetries}
                  onChange={(e) => p('fragmentRetries', e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="conc-frag">Concurrent fragments</Label>
                <Input
                  id="conc-frag"
                  inputMode="numeric"
                  value={value.concurrentFragments}
                  onChange={(e) => p('concurrentFragments', e.target.value)}
                />
              </div>
            </div>
            <div className="flex flex-wrap items-end gap-4">
              <Check
                id="geo"
                checked={value.geoBypass}
                onChange={(v) => p('geoBypass', v)}
                label="Geo bypass"
              />
              <div className="min-w-[120px] flex-1 space-y-2">
                <Label htmlFor="geo-cc">Country code</Label>
                <Input
                  id="geo-cc"
                  placeholder="US"
                  maxLength={2}
                  className="font-mono uppercase"
                  value={value.geoBypassCountry}
                  onChange={(e) => p('geoBypassCountry', e.target.value.toUpperCase())}
                />
              </div>
            </div>
          </AccordionContent>
        </AccordionItem>
      ) : null}
    </Accordion>
  );
}
