import { useContext } from "react";
import { EmitterContext } from "../context/emitterContext";

export const useEmitter = () => {
  const context = useContext(EmitterContext);
  if (!context) {
    throw new Error("useEmitter must be used within an EmitterProvider");
  }
  return context;
};