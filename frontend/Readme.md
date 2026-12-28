# DataMind AI | Frontend

![React](https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=white) ![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat&logo=vite&logoColor=white) ![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=flat&logo=tailwindcss&logoColor=white)

The web interface for the DataMind AI analytics workspace.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Demo](#demo)
- [Technologies Used](#technologies-used)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Sections](#sections)
- [Configuration](#configuration)
- [Sign-in](#sign-in)
- [Customization Guide](#customization-guide)
- [Responsive Design](#responsive-design)
- [Performance Optimization](#performance-optimization)
- [Future Enhancements](#future-enhancements)
- [Contributing](#contributing)
- [License](#license)
- [Contact](#contact)
- [Acknowledgments](#acknowledgments)

## Overview

This is the React single-page app for DataMind AI. It talks to the FastAPI backend to upload, explore and report on data.

## Features

- **📱 Responsive Layout**: Adapts to desktop, tablet and mobile widths
- **📊 Interactive Charts**: Built with Plotly
- **🤖 AI Chat**: Markdown answers with tables and charts
- **🔍 Easy Navigation**: Sidebar sections for each task
- **🌙 Reduced Motion**: Respects the system motion setting

## Demo

Visit the live app: [DataMind AI](https://datamind-ai-ready.onrender.com/)

## Technologies Used

- **Core**: React 18, Vite 6, JavaScript
- **Styling**: Tailwind CSS 4 and custom CSS
- **Libraries**: Axios, Plotly, TanStack Table, React Markdown, Lucide icons

## Project Structure

```text
frontend/
├── src/main.jsx        # Components and API calls
├── src/index.css       # Styles and responsive layout
├── public/             # Static assets
├── index.html          # HTML entry
├── vite.config.js      # Plugins and local API proxy
├── nginx.conf          # Container server and API proxy
├── Dockerfile          # Production build
└── vercel.json         # Route fallback for Vercel
```

## Getting Started

### Prerequisites

- Node.js 20 or newer
- The backend running on port 8000

### Installation

```bash
git clone https://github.com/Manish-Mahato-2027/DataMind-AI.git
cd DataMind-AI/frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Use `npm run build` for a production build in `dist/`.

## Sections

- **Overview**: Summary of the selected dataset
- **Datasets**: Upload, preview, clean and view versions
- **AI Analyst**: Ask questions about your data
- **Visualizations**: Choose fields and view charts
- **Predictions**: Forecast trends
- **Reports**: Generate and download files
- **Settings**: Account details

## Configuration

`VITE_API_BASE_URL` is the API address, without `/api`. It is applied at build time, so rebuild after changing it. `.env.production` holds the deployed value. Leave it empty to use a proxy.

## Sign-in

The login token is stored in `localStorage` as `datamind_access_token` and sent with each request.

## Customization Guide

- **Chart colors**: edit `chartPalette` in `src/main.jsx`.
- **Sidebar items**: edit the `navigation` list in `src/main.jsx`, and add the matching page content.
- **Styles**: edit `src/index.css`.

## Responsive Design

The layout changes at these maximum widths: 1450px, 1190px, 860px and 650px.

## Performance Optimization

- Plotly is loaded only when a chart needs it.
- The smaller basic Plotly build is used.

## Future Enhancements

- [ ] Split `main.jsx` into smaller components
- [ ] Add automated tests

## Contributing

1. **Fork the repository**
2. **Create a branch**: `git checkout -b feature/YourFeature`
3. **Commit your changes**: `git commit -m "Add YourFeature"`
4. **Push**: `git push origin feature/YourFeature`
5. **Open a Pull Request**

## License

No license has been added yet.

## Contact

**Manish Kumar Mahato**

- **Email**: [manishmahato2027@gmail.com](mailto:manishmahato2027@gmail.com)
- **LinkedIn**: [Manish Mahato](https://www.linkedin.com/in/manish-mahato-6bb07029a/)
- **GitHub**: [Manish-Mahato-2027](https://github.com/Manish-Mahato-2027)

## Acknowledgments

- **React**, **Vite** and **Tailwind CSS**
- **Plotly** and **Lucide**

---

**Made with ❤️ by Manish Kumar Mahato**

### Quick Links

- [View Live App](https://datamind-ai-ready.onrender.com/)
- [Report Issues](https://github.com/Manish-Mahato-2027/DataMind-AI/issues)

**⭐ Star this repo if you found it helpful!**
