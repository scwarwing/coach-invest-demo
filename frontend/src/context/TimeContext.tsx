import React, { createContext, useContext, useState, ReactNode } from 'react';

export type TimePeriod = '3Y' | '1Y' | '1M' | '1W';

interface TimeContextType {
  selectedPeriod: TimePeriod;
  setSelectedPeriod: (period: TimePeriod) => void;
}

const TimeContext = createContext<TimeContextType | undefined>(undefined);

export const useTimeContext = () => {
  const context = useContext(TimeContext);
  if (context === undefined) {
    throw new Error('useTimeContext must be used within a TimeProvider');
  }
  return context;
};

interface TimeProviderProps {
  children: ReactNode;
}

export const TimeProvider: React.FC<TimeProviderProps> = ({ children }) => {
  const [selectedPeriod, setSelectedPeriod] = useState<TimePeriod>('1Y');

  return (
    <TimeContext.Provider value={{ selectedPeriod, setSelectedPeriod }}>
      {children}
    </TimeContext.Provider>
  );
};
