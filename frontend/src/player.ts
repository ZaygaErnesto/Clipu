import { create } from "zustand";

// Imperative seek bridge: PreviewPlayer registers the concrete seek function,
// while any component can call `seek(t)`. `currentTime` updates drive playhead
// rendering without keeping the player object in React state.
let seekImpl: ((t: number) => void) | null = null;

interface PlayerState {
  currentTime: number;
  duration: number;
  ready: boolean;
  seek: (t: number) => void;
  registerSeek: (fn: (t: number) => void) => void;
  setTime: (t: number) => void;
  setDuration: (d: number) => void;
  setReady: (r: boolean) => void;
}

export const usePlayer = create<PlayerState>((set) => ({
  currentTime: 0,
  duration: 0,
  ready: false,
  seek: (t) => seekImpl?.(t),
  registerSeek: (fn) => {
    seekImpl = fn;
  },
  setTime: (currentTime) => set({ currentTime }),
  setDuration: (duration) => set({ duration }),
  setReady: (ready) => set({ ready }),
}));
