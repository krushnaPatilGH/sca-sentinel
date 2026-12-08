import "./globals.css";

export const metadata = {
  title: "SCA Sentinel",
  description: "Software supply-chain security dashboard",
};

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
