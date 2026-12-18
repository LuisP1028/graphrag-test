export interface GraphRAGDebugHook {
  getCanvasNodeCount: () => number;
  getCanvasEdgeCount: () => number;
  getNodePositions: () => Record<string, { x: number; y: number }>;
  getHighlightedNodeIds: () => string[];
  getHighlightedEdgeIds: () => string[];
  selectNodeById: (nodeId: string) => void;
  fitGraph: () => void;
}

declare global {
  interface Window {
    __GRAPHRAG_DEBUG__?: GraphRAGDebugHook;
  }
}

export {};
