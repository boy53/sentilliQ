import type { ResolvedLocation } from "../../types";

export interface MapLocationCluster {
  centroid: [number, number];
  indices: number[];
}

export function clusterMapLocations(
  locations: ResolvedLocation[],
  thresholdDegrees = 0.08,
): MapLocationCluster[] {
  const clusters: MapLocationCluster[] = [];
  for (let idx = 0; idx < locations.length; idx += 1) {
    const loc = locations[idx];
    const match = clusters.find((cluster) => {
      const [cLat, cLon] = cluster.centroid;
      return (
        Math.abs(loc.latitude - cLat) <= thresholdDegrees &&
        Math.abs(loc.longitude - cLon) <= thresholdDegrees
      );
    });
    if (!match) {
      clusters.push({
        centroid: [loc.latitude, loc.longitude],
        indices: [idx],
      });
    } else {
      const count = match.indices.length;
      match.centroid = [
        (match.centroid[0] * count + loc.latitude) / (count + 1),
        (match.centroid[1] * count + loc.longitude) / (count + 1),
      ];
      match.indices.push(idx);
    }
  }
  return clusters;
}
