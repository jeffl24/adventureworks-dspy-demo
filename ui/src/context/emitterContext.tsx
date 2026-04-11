import React, { createContext } from "react";
import mitt, { Emitter } from "mitt";

type Events = {
  all_sessions_deleted: void;
  // customEvent: { message: string }; // Example event w/ payload
};

// Create the emitter instance
const emitter: Emitter<Events> = mitt<Events>();

// Create the React Context
export const EmitterContext = createContext<Emitter<Events> | null>(null);

// EmitterProvider component
export const EmitterProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return <EmitterContext.Provider value={emitter}>{children}</EmitterContext.Provider>;
};