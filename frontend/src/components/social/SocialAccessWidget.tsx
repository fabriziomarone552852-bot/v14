import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { UserAvatar } from '@/components/shared/utils/UserAvatar';

export const SocialAccessWidget: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();

  if (!user) return null;

  return (
    <button
      onClick={() => navigate('/social')}
      className="w-10 h-10 rounded-full border border-gray-200 shadow-sm bg-white overflow-hidden flex items-center justify-center hover:shadow-md hover:border-blue-300 transition-all cursor-pointer group"
      title="Profilo & Social"
    >
      <UserAvatar
        src={user.profile_picture_url}
        username={user.username}
        className="w-full h-full flex items-center justify-center"
        imgClassName="w-full h-full object-cover group-hover:scale-105 transition-transform"
        fallbackClassName="text-sm font-black text-gray-500 uppercase group-hover:text-blue-600 transition-colors"
      />
    </button>
  );
};
