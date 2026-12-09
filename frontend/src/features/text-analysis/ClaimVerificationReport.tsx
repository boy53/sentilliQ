import { useState } from "react";
import { BaseMapViewport } from "../../components/map/BaseMapViewport";
import type { FactVerifyResponse } from "../../types";
import { isValidCoordinatePair } from "../../utils";
import { VerificationEvidenceSection } from "../results/VerificationEvidenceSection";

export function ClaimVerificationReport({
  result,
}: {
  result: FactVerifyResponse;
}) {
  const [selectedLocationIdx, setSelectedLocationIdx] = useState<number | null>(
    null,
  );
  const validGeoLocations = (result.geolocation?.locations ?? []).filter(
    (location) => isValidCoordinatePair(location.latitude, location.longitude),
  );

  return (
    <section aria-labelledby="claim-results-heading" className="space-y-4">
      <div className="rounded-xl border border-border-subtle bg-elevated/45 p-4">
        <p
          id="claim-results-heading"
          className="text-xs font-medium text-ink-muted"
        >
          Verified claim
        </p>
        <p className="mt-1 text-sm font-medium text-ink">
          &ldquo;{result.claim}&rdquo;
        </p>
      </div>

      <VerificationEvidenceSection
        verification={result.verification}
        claimText={result.claim}
        proofMarkdown={result.proof_markdown}
      />

      {validGeoLocations.length > 0 && (
        <BaseMapViewport
          locations={validGeoLocations}
          selectedIndex={selectedLocationIdx}
          onSelectLocation={setSelectedLocationIdx}
          onResetSelection={() => setSelectedLocationIdx(null)}
        />
      )}
    </section>
  );
}
