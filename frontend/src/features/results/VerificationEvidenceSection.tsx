import {
  BookOpen,
  CheckCircle2,
  ExternalLink,
  Globe,
  Newspaper,
  ShieldCheck,
} from "lucide-react";
import {
  Badge,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  type BadgeVariant,
} from "../../components/ui";
import type {
  ClaimVerificationStatus,
  EvidenceSourceType,
  EvidenceVerdict,
  EvidenceVerificationResult,
  NewsStanceHint,
  UrlExtractionSummary,
  VerificationSourceStatus,
} from "../../types";
import { formatBytes, formatScorePercent, formatTimestamp } from "../../utils";

function toSafeHttpUrl(rawUrl: string | null | undefined): string | null {
  if (!rawUrl) {
    return null;
  }
  try {
    const parsed = new URL(rawUrl.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

const SOURCE_STATUS_CONFIG: Record<
  VerificationSourceStatus,
  { label: string; variant: BadgeVariant }
> = {
  available: { label: "Available", variant: "success" },
  unavailable: { label: "Unavailable", variant: "neutral" },
  disabled: { label: "Disabled", variant: "outline" },
  error: { label: "Error", variant: "danger" },
};

const STANCE_CONFIG: Record<
  NewsStanceHint,
  { label: string; variant: BadgeVariant }
> = {
  corroborating: { label: "Corroborating", variant: "success" },
  contradicting: { label: "Contradicting", variant: "danger" },
  related: { label: "Related coverage", variant: "info" },
};

const VERDICT_CONFIG: Record<
  EvidenceVerdict,
  { label: string; variant: BadgeVariant }
> = {
  supported: { label: "Corroborated", variant: "success" },
  partially_supported: { label: "Partially supported", variant: "info" },
  contested: { label: "Contested evidence", variant: "warning" },
  refuted: { label: "Contradicted / Refuted", variant: "danger" },
  unverified: { label: "Unverified externally", variant: "neutral" },
};

const CLAIM_STATUS_CONFIG: Record<
  ClaimVerificationStatus,
  { label: string; variant: BadgeVariant }
> = {
  supported: { label: "Supported", variant: "success" },
  contested: { label: "Contested", variant: "warning" },
  refuted: { label: "Refuted", variant: "danger" },
  unverified: { label: "Unverified", variant: "neutral" },
};

const SOURCE_TYPE_LABELS: Record<EvidenceSourceType, string> = {
  fact_check: "Fact-check",
  wikipedia: "Wikipedia",
  news: "News",
};

function formatNewsProviderName(provider: string | null | undefined): string {
  if (provider === "gdelt") {
    return "GDELT Open News";
  }
  if (provider === "google_news_rss") {
    return "Google News RSS";
  }
  if (provider === "newsapi") {
    return "NewsAPI";
  }
  return "News coverage cross-check";
}

function SourceStatusBadge({ status }: { status: VerificationSourceStatus }) {
  const cfg = SOURCE_STATUS_CONFIG[status] ?? {
    label: status,
    variant: "outline" as const,
  };
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>;
}

export function VerificationEvidenceSection({
  urlExtraction,
  verification,
}: {
  urlExtraction?: UrlExtractionSummary | null;
  verification?: EvidenceVerificationResult | null;
}) {
  if (!urlExtraction && !verification) {
    return null;
  }

  const safeSubmittedUrl = toSafeHttpUrl(urlExtraction?.final_url);
  const claims = verification?.claims ?? [];
  const passages = verification?.evidence_passages ?? [];
  const knowledge = verification?.knowledge_base ?? null;
  const hasRagBreakdown = passages.length > 0 || claims.length > 0;
  const overallVerdict = verification?.overall_verdict ?? "unverified";
  const verdictCfg =
    VERDICT_CONFIG[overallVerdict] ?? VERDICT_CONFIG.unverified;

  return (
    <div className="space-y-6">
      {urlExtraction && (
        <Card>
          <CardHeader>
            <div className="min-w-0">
              <CardTitle className="flex items-center gap-2">
                <Globe
                  className="h-4 w-4 text-teal-600 dark:text-teal-400"
                  aria-hidden="true"
                />
                Fetched webpage article
              </CardTitle>
              <CardDescription>
                Extracted prose and raster imagery from the submitted URL.
              </CardDescription>
            </div>
            <Badge variant="outline">{urlExtraction.content_type}</Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <dl className="grid gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800 sm:grid-cols-2 lg:grid-cols-4">
              <div className="min-w-0 sm:col-span-2">
                <dt className="text-slate-500 dark:text-slate-400">
                  Source URL
                </dt>
                <dd className="mt-0.5 truncate font-medium text-slate-900 dark:text-slate-100">
                  {safeSubmittedUrl ? (
                    <a
                      href={safeSubmittedUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-sky-700 hover:underline dark:text-sky-400"
                    >
                      <span className="truncate">
                        {urlExtraction.page_title || urlExtraction.final_url}
                      </span>
                      <ExternalLink
                        className="h-3 w-3 shrink-0"
                        aria-hidden="true"
                      />
                    </a>
                  ) : (
                    <span>
                      {urlExtraction.page_title || urlExtraction.final_url}
                    </span>
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500 dark:text-slate-400">
                  Extracted text
                </dt>
                <dd className="mt-0.5 tabular-nums font-medium text-slate-900 dark:text-slate-100">
                  {urlExtraction.extracted_text_chars.toLocaleString()} chars ·{" "}
                  {formatBytes(urlExtraction.content_length_bytes)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500 dark:text-slate-400">
                  Page images inspected
                </dt>
                <dd className="mt-0.5 tabular-nums font-medium text-slate-900 dark:text-slate-100">
                  {urlExtraction.images_analyzed} analyzed (
                  {urlExtraction.images_found} found)
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      )}

      {verification && (
        <Card>
          <CardHeader>
            <div className="min-w-0">
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck
                  className="h-4 w-4 text-teal-600 dark:text-teal-400"
                  aria-hidden="true"
                />
                Fact-check and news verification
              </CardTitle>
              <CardDescription>
                {verification.status_reason ||
                  "Grounded evidence retrieval across open encyclopedic knowledge, live news, and fact-check registries."}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {hasRagBreakdown && (
                <Badge variant={verdictCfg.variant}>{verdictCfg.label}</Badge>
              )}
              {verification.cache_hit && (
                <Badge variant="outline">Cached</Badge>
              )}
              <Badge
                variant={
                  verification.status === "completed"
                    ? "success"
                    : verification.status === "partial"
                      ? "warning"
                      : "neutral"
                }
                className="capitalize"
              >
                {verification.status}
              </Badge>
            </div>
          </CardHeader>

          <CardContent className="space-y-5 text-xs">
            {/* Grounded RAG Synthesis */}
            {verification.grounded_summary && (
              <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3.5 dark:border-teal-900/60 dark:bg-teal-950/30">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-slate-100">
                    <CheckCircle2
                      className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400"
                      aria-hidden="true"
                    />
                    Evidence-grounded synthesis
                  </p>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] tabular-nums text-slate-600 dark:text-slate-300">
                    {verification.evidence_confidence != null && (
                      <span>
                        Evidence confidence:{" "}
                        <strong className="font-semibold text-slate-900 dark:text-slate-100">
                          {formatScorePercent(verification.evidence_confidence)}
                        </strong>
                      </span>
                    )}
                    {verification.processing_ms != null && (
                      <span>{verification.processing_ms} ms</span>
                    )}
                  </div>
                </div>
                <p className="mt-1.5 leading-relaxed text-slate-700 dark:text-slate-300">
                  {verification.grounded_summary}
                </p>
              </div>
            )}

            {/* Claim-by-claim RAG Evaluation */}
            {claims.length > 0 && (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="font-semibold text-slate-900 dark:text-slate-100">
                    Extracted claims ({claims.length})
                  </h4>
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">
                    Scored for check-worthiness &amp; matched against passages
                  </span>
                </div>
                <ul className="space-y-2">
                  {claims.map((claim, idx) => {
                    const cCfg =
                      CLAIM_STATUS_CONFIG[claim.status] ??
                      CLAIM_STATUS_CONFIG.unverified;
                    return (
                      <li
                        key={`${claim.claim_text.slice(0, 32)}-${idx}`}
                        className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <p className="flex-1 font-medium text-slate-900 dark:text-slate-100">
                            &ldquo;{claim.claim_text}&rdquo;
                          </p>
                          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                            <Badge variant="outline" className="tabular-nums">
                              Check-worthy{" "}
                              {formatScorePercent(claim.check_worthiness)}
                            </Badge>
                            <Badge variant={cCfg.variant}>{cCfg.label}</Badge>
                          </div>
                        </div>
                        <p className="mt-1.5 text-slate-600 dark:text-slate-400">
                          {claim.rationale}
                        </p>
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="tabular-nums">
                            {claim.supporting_count} supporting ·{" "}
                            {claim.contradicting_count} contradicting ·{" "}
                            {claim.related_count} related
                          </span>
                          {claim.evidence_ids.map((eid) => (
                            <Badge
                              key={eid}
                              variant="info"
                              className="tabular-nums"
                            >
                              [{eid}]
                            </Badge>
                          ))}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}

            {/* BM25 Ranked Evidence Passages */}
            {passages.length > 0 && (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="font-semibold text-slate-900 dark:text-slate-100">
                    Ranked evidence passages ({passages.length})
                  </h4>
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">
                    Ordered by BM25 relevance &amp; entity match
                  </span>
                </div>
                <ul className="space-y-2.5">
                  {passages.map((passage) => {
                    const safeUrl = toSafeHttpUrl(passage.url);
                    const stanceCfg =
                      STANCE_CONFIG[passage.stance] ?? STANCE_CONFIG.related;
                    return (
                      <li
                        key={passage.id}
                        className="rounded-lg border border-slate-200/90 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0 flex-1 space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge variant="outline" className="tabular-nums">
                                [{passage.id}]
                              </Badge>
                              <Badge variant="neutral">
                                {SOURCE_TYPE_LABELS[passage.source_type]} ·{" "}
                                {passage.provider}
                              </Badge>
                              {passage.rating && (
                                <Badge variant="warning">
                                  Rated: {passage.rating}
                                </Badge>
                              )}
                            </div>
                            {safeUrl ? (
                              <a
                                href={safeUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 font-semibold text-sky-700 hover:underline dark:text-sky-400"
                              >
                                <span>{passage.title}</span>
                                <ExternalLink
                                  className="h-3 w-3 shrink-0"
                                  aria-hidden="true"
                                />
                              </a>
                            ) : (
                              <p className="font-semibold text-slate-900 dark:text-slate-100">
                                {passage.title}
                              </p>
                            )}
                          </div>
                          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                            <Badge variant="outline" className="tabular-nums">
                              Match{" "}
                              {formatScorePercent(passage.relevance_score)}
                            </Badge>
                            <Badge variant={stanceCfg.variant}>
                              {stanceCfg.label}
                            </Badge>
                          </div>
                        </div>
                        <p className="mt-1.5 leading-relaxed text-slate-700 dark:text-slate-300">
                          {passage.snippet}
                        </p>
                        <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                          {passage.publisher && (
                            <span>Source: {passage.publisher}</span>
                          )}
                          {passage.published_at && (
                            <span>{formatTimestamp(passage.published_at)}</span>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}

            {/* Source Breakdown: kept directly visible when no ranked passages exist,
                or tucked cleanly into an expandable disclosure once passages are rendered */}
            <details
              open={passages.length === 0}
              className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
            >
              <summary className="cursor-pointer select-none font-semibold text-slate-800 dark:text-slate-200">
                Verification sources &amp; provider coverage
              </summary>
              <div className="mt-3 space-y-4">
                {knowledge && (
                  <div className="space-y-2 rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-slate-100">
                          <BookOpen
                            className="h-3.5 w-3.5 text-slate-400"
                            aria-hidden="true"
                          />
                          Wikipedia Reference Knowledge
                        </p>
                        {knowledge.status_reason && (
                          <p className="text-slate-500 dark:text-slate-400">
                            {knowledge.status_reason}
                          </p>
                        )}
                      </div>
                      <SourceStatusBadge status={knowledge.status} />
                    </div>
                    {knowledge.articles.length > 0 && (
                      <ul className="space-y-2 pt-1">
                        {knowledge.articles.map((art, idx) => {
                          const safeUrl = toSafeHttpUrl(art.url);
                          return (
                            <li
                              key={`${art.url}-${idx}`}
                              className="rounded-md border border-slate-200/80 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-950/60"
                            >
                              {safeUrl ? (
                                <a
                                  href={safeUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1 font-medium text-sky-700 hover:underline dark:text-sky-400"
                                >
                                  <span>{art.title}</span>
                                  <ExternalLink
                                    className="h-3 w-3 shrink-0"
                                    aria-hidden="true"
                                  />
                                </a>
                              ) : (
                                <span className="font-medium text-slate-900 dark:text-slate-100">
                                  {art.title}
                                </span>
                              )}
                              <p className="mt-1 line-clamp-2 text-slate-600 dark:text-slate-400">
                                {art.extract}
                              </p>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}

                {/* Google Fact Check API */}
                <div className="space-y-2 rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900 dark:text-slate-100">
                        Google Fact Check API
                      </p>
                      {verification.fact_check.status_reason && (
                        <p className="text-slate-500 dark:text-slate-400">
                          {verification.fact_check.status_reason}
                        </p>
                      )}
                    </div>
                    <SourceStatusBadge
                      status={verification.fact_check.status}
                    />
                  </div>

                  {verification.fact_check.matches.length > 0 && (
                    <ul className="space-y-2 pt-1">
                      {verification.fact_check.matches.map((match, idx) => {
                        const safeUrl = toSafeHttpUrl(match.review_url);
                        return (
                          <li
                            key={`${match.claim_text.slice(0, 32)}-${idx}`}
                            className="rounded-md border border-slate-200/80 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-950/60"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="font-medium text-slate-900 dark:text-slate-100">
                                &ldquo;{match.claim_text}&rdquo;
                              </p>
                              {match.textual_rating && (
                                <Badge variant="warning">
                                  {match.textual_rating}
                                </Badge>
                              )}
                            </div>
                            <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                              {match.publisher_name && (
                                <span>Publisher: {match.publisher_name}</span>
                              )}
                              {match.claimant && (
                                <span>Claimant: {match.claimant}</span>
                              )}
                              {match.review_date && (
                                <span>
                                  {formatTimestamp(match.review_date)}
                                </span>
                              )}
                              {safeUrl && (
                                <a
                                  href={safeUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1 font-medium text-sky-700 hover:underline dark:text-sky-400"
                                >
                                  {match.title || "Read fact-check"}
                                  <ExternalLink
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                </a>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>

                {/* ClaimBuster */}
                <div className="space-y-2 rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900 dark:text-slate-100">
                        ClaimBuster check-worthiness
                      </p>
                      {verification.claimbuster.status_reason && (
                        <p className="text-slate-500 dark:text-slate-400">
                          {verification.claimbuster.status_reason}
                        </p>
                      )}
                    </div>
                    <SourceStatusBadge
                      status={verification.claimbuster.status}
                    />
                  </div>

                  {verification.claimbuster.max_score !== null && (
                    <div className="flex flex-wrap gap-4 text-[11px] tabular-nums text-slate-600 dark:text-slate-300">
                      <span>
                        Peak score:{" "}
                        <strong className="font-semibold text-slate-900 dark:text-slate-100">
                          {formatScorePercent(
                            verification.claimbuster.max_score,
                          )}
                        </strong>
                      </span>
                      {verification.claimbuster.mean_score !== null && (
                        <span>
                          Mean score:{" "}
                          <strong className="font-semibold text-slate-900 dark:text-slate-100">
                            {formatScorePercent(
                              verification.claimbuster.mean_score,
                            )}
                          </strong>
                        </span>
                      )}
                    </div>
                  )}

                  {verification.claimbuster.top_claims.length > 0 && (
                    <ul className="space-y-1.5 pt-1">
                      {verification.claimbuster.top_claims.map((claim, idx) => (
                        <li
                          key={`${claim.sentence.slice(0, 24)}-${idx}`}
                          className="flex flex-wrap items-start justify-between gap-2 rounded-md border border-slate-200/80 px-2.5 py-2 dark:border-slate-800"
                        >
                          <span className="flex-1 text-slate-800 dark:text-slate-200">
                            {claim.sentence}
                          </span>
                          <Badge
                            variant="info"
                            className="shrink-0 tabular-nums"
                          >
                            {formatScorePercent(claim.score)}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* News cross-check */}
                <div className="space-y-2 rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-slate-100">
                        <Newspaper
                          className="h-3.5 w-3.5 text-slate-400"
                          aria-hidden="true"
                        />
                        {formatNewsProviderName(
                          verification.news_coverage.provider,
                        )}
                      </p>
                      {verification.news_coverage.status_reason && (
                        <p className="text-slate-500 dark:text-slate-400">
                          {verification.news_coverage.status_reason}
                          {verification.news_coverage.query
                            ? ` · Query: "${verification.news_coverage.query}"`
                            : ""}
                        </p>
                      )}
                    </div>
                    <SourceStatusBadge
                      status={verification.news_coverage.status}
                    />
                  </div>

                  {verification.news_coverage.articles.length > 0 && (
                    <ul className="space-y-2 pt-1">
                      {verification.news_coverage.articles.map(
                        (article, idx) => {
                          const safeUrl = toSafeHttpUrl(article.url);
                          const stanceCfg = STANCE_CONFIG[article.stance_hint];
                          return (
                            <li
                              key={`${article.url}-${idx}`}
                              className="rounded-md border border-slate-200/80 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-950/60"
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div className="min-w-0 flex-1">
                                  {safeUrl ? (
                                    <a
                                      href={safeUrl}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="inline-flex items-center gap-1 font-medium text-sky-700 hover:underline dark:text-sky-400"
                                    >
                                      <span>{article.title}</span>
                                      <ExternalLink
                                        className="h-3 w-3 shrink-0"
                                        aria-hidden="true"
                                      />
                                    </a>
                                  ) : (
                                    <span className="font-medium text-slate-900 dark:text-slate-100">
                                      {article.title}
                                    </span>
                                  )}
                                  {article.description && (
                                    <p className="mt-1 line-clamp-2 text-slate-600 dark:text-slate-400">
                                      {article.description}
                                    </p>
                                  )}
                                </div>
                                <Badge variant={stanceCfg.variant}>
                                  {stanceCfg.label}
                                </Badge>
                              </div>
                              <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                                {article.source_name && (
                                  <span>Source: {article.source_name}</span>
                                )}
                                {article.published_at && (
                                  <span>
                                    {formatTimestamp(article.published_at)}
                                  </span>
                                )}
                              </div>
                            </li>
                          );
                        },
                      )}
                    </ul>
                  )}
                </div>
              </div>
            </details>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
