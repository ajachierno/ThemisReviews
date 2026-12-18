export const PROTO_COLOR: Record<string, string>
export const TOPOLOGY: Record<string, 'mesh' | 'star'>
export const DEVICES: { type: string; p: number[]; root?: string; roam?: number }[]
export interface SceneApi {
  setProtocol(proto: string | null, lit: Set<string>): void
  setType(type: string | null): void
  backend: string
  dispose(): void
}
export function createScene(
  canvas: HTMLCanvasElement,
  labelHost: HTMLElement,
  opts: { mobile: boolean; reducedMotion: boolean; bg?: number; forceWebGL?: boolean; onPick: (t: string) => void; onHover?: (t: string | null) => void },
): Promise<SceneApi>
