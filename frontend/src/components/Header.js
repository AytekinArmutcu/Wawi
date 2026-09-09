import React from 'react';
import { Bell } from 'lucide-react';
import GlobalSearch from './GlobalSearch';
import { initialen, nutzerName } from '../utils/sessionUser';

const Header = ({ user }) => {
  const currentTime = new Date().toLocaleDateString('de-DE', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  });

  return (
    <header className="bg-white border-b border-gray-200 px-6 py-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">
            Willkommen zurück
          </h1>
          <p className="text-sm text-gray-500">{currentTime}</p>
        </div>

        <div className="flex items-center space-x-4">
          <GlobalSearch />

          {/* Notifications */}
          <button className="p-2 text-gray-400 hover:text-gray-600 rounded-md hover:bg-gray-100">
            <Bell className="h-5 w-5" />
          </button>

          {/* User avatar */}
          <div className="h-8 w-8 bg-primary rounded-full flex items-center justify-center">
            <span className="text-sm font-medium text-white" title={nutzerName(user)}>
              {initialen(user)}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;
