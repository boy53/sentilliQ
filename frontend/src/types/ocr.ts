import type { ModuleResultBase } from "./common";

export interface BoundingBox {
  x_min: number;
  y_min: number;
  x_max: number;
  y_max: number;
}

export interface OCRTextRegion {
  text: string;
  confidence: number;
  bbox: BoundingBox;
  frame_index: number | null;
  timestamp_seconds: number | null;
  filtered_as_ui_chrome: boolean;
}

export interface OCRResult extends ModuleResultBase {
  raw_text: string;
  cleaned_text: string;
  alphabetic_token_count: number;
  regions: OCRTextRegion[];
  frames_sampled: number;
  deduplicated_line_count: number;
  ui_chrome_stripped_count: number;
}
