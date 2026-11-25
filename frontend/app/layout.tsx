import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import '@fontsource/chakra-petch/latin-600.css';
import '@fontsource/chakra-petch/latin-700.css';
import '@fontsource/inter/latin-400.css';
import '@fontsource/inter/latin-600.css';
import '@fontsource/jetbrains-mono/latin-400.css';
import '@fontsource/jetbrains-mono/latin-600.css';
import './globals.css';

export const metadata: Metadata = {
  title: 'Internship Finder | Command Deck',
  description: 'Find internships by role, skills and stipend, and inspect the evidence behind each match.',
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
