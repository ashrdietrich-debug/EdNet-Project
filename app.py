from flask import Flask, render_template, jsonify, request
import pandas as pd
import json

app = Flask(__name__)

# ============================================================
# LOAD DATA
# ============================================================
print("Loading data...")
try:
    user_profiles = pd.read_csv('data/student_strategy_profiles.csv')
    session_fatigue = pd.read_csv('data/session_fatigue.csv')
    user_fatigue = pd.read_csv('data/user_fatigue_profiles.csv')
    
    # Parse timestamps
    session_fatigue['start_time'] = pd.to_datetime(session_fatigue['start_time'], unit='ms')
    session_fatigue['date'] = session_fatigue['start_time'].dt.date
    session_fatigue['week'] = session_fatigue['start_time'].dt.isocalendar().week
    
    print(f"✓ Loaded {len(user_profiles)} students")
    print(f"✓ Loaded {len(session_fatigue)} sessions")
except Exception as e:
    print(f"✗ Error: {e}")
    print("Make sure CSV files are in the 'data/' folder!")

# Strategy profile descriptions

PROFILES = {
    0: {
        'name': 'Rapid Guessers',
        'color': '#FF6B6B',
        'icon': '⚡',
        'desc': 'Fast-paced learners with short response times, may rush through material'
    },
    1: {
        'name': 'Deliberate Learners',
        'color': '#4ECDC4',
        'icon': '🎯',
        'desc': 'Thoughtful, methodical approach with help-seeking behavior'
    },
    2: {
        'name': 'Persistent Strivers',
        'color': '#95E1D3',
        'icon': '💪',
        'desc': 'Multiple attempts, revisions, high effort investment'
    },
    3: {
        'name': 'Efficient Experts',
        'color': '#FFE66D',
        'icon': '⭐',
        'desc': 'Fast and accurate, optimal performance'
    },
    4: {
        'name': 'Inconsistent Learners',
        'color': '#A8DADC',
        'icon': '🎲',
        'desc': 'Variable engagement and performance patterns'
    }
}

# ============================================================
# WEB PAGES (Routes)
# ============================================================

@app.route('/')
def home():
    """Main dashboard page"""
    # Calculate summary statistics
    summary = {
        'total_students': len(user_profiles),
        'total_sessions': len(session_fatigue),
        'avg_fatigue': session_fatigue['fatigued'].mean() * 100,
        'at_risk': len(user_fatigue[user_fatigue['fatigue_rate'] > 0.4])
    }
    
    # Merge data for profile breakdown
    students_merged = user_profiles.merge(
        user_fatigue[['user', 'fatigue_rate']], 
        on='user', 
        how='left'
    )
    
    students_merged['fatigue_rate'] = students_merged['fatigue_rate'].fillna(0)
    students_merged['risk_level'] = students_merged['fatigue_rate'].apply(
        lambda x: 'high' if x > 0.4 else ('medium' if x > 0.25 else 'low')
    )
    
    # Strategy profile breakdown
    profile_breakdown = []
    for cluster in sorted(students_merged['cluster'].unique()):
        cluster_data = students_merged[students_merged['cluster'] == cluster]
        profile_info = PROFILES.get(int(cluster), {})
        
        profile_breakdown.append({
            'cluster': int(cluster),
            'name': profile_info.get('name', f'Cluster {cluster}'),
            'icon': profile_info.get('icon', '📊'),
            'color': profile_info.get('color', '#cccccc'),
            'description': profile_info.get('desc', ''),
            'count': len(cluster_data),
            'percentage': (len(cluster_data) / len(students_merged) * 100),
            'avg_fatigue': cluster_data['fatigue_rate'].mean(),
            'high_risk_count': len(cluster_data[cluster_data['risk_level'] == 'high'])
        })
    
    summary['profiles'] = profile_breakdown
    
    return render_template('index.html', summary=summary)

@app.route('/students')
def students_page():
    """Student list page - optimized for large datasets"""
    try:
        # Just pass summary statistics, not all students
        students_merged = user_profiles.merge(
            user_fatigue[['user', 'fatigue_rate']], 
            on='user', 
            how='left'
        )
        
        students_merged['fatigue_rate'] = students_merged['fatigue_rate'].fillna(0)
        students_merged['risk_level'] = students_merged['fatigue_rate'].apply(
            lambda x: 'high' if x > 0.4 else ('medium' if x > 0.25 else 'low')
        )
        
        # Calculate summary statistics
        summary = {
            'total': len(students_merged),
            'high_risk': len(students_merged[students_merged['risk_level'] == 'high']),
            'medium_risk': len(students_merged[students_merged['risk_level'] == 'medium']),
            'low_risk': len(students_merged[students_merged['risk_level'] == 'low']),
            'clusters': students_merged['cluster'].value_counts().to_dict()
        }
        
        print(f"✓ Rendering students page for {summary['total']} students")
        
        return render_template('students_large.html', summary=summary)
        
    except Exception as e:
        print(f"✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return f"Error: {e}", 500


@app.route('/api/students-search')
def api_students_search():
    """API endpoint for searching students (server-side)"""
    try:
        # Get query parameters
        search_term = request.args.get('search', '').lower()
        risk_filter = request.args.get('risk', '')
        cluster_filter = request.args.get('cluster', '')
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        
        # Merge data
        students = user_profiles.merge(
            user_fatigue[['user', 'fatigue_rate']], 
            on='user', 
            how='left'
        )
        
        students['fatigue_rate'] = students['fatigue_rate'].fillna(0)
        students['risk_level'] = students['fatigue_rate'].apply(
            lambda x: 'high' if x > 0.4 else ('medium' if x > 0.25 else 'low')
        )
        students['profile_name'] = students['cluster'].apply(
            lambda x: PROFILES.get(int(x), {}).get('name', f'Cluster {x}')
        )
        
        # Apply filters
        if search_term:
            students = students[students['user'].str.lower().str.contains(search_term)]
        
        if risk_filter:
            students = students[students['risk_level'] == risk_filter]
        
        if cluster_filter:
            students = students[students['cluster'] == int(cluster_filter)]
        
        # Calculate total before pagination
        total = len(students)
        
        # Pagination
        start = (page - 1) * per_page
        end = start + per_page
        students_page = students.iloc[start:end]
        
        # Convert to dict
        result = {
            'students': students_page[['user', 'cluster', 'profile_name', 'fatigue_rate', 'risk_level']].to_dict('records'),
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': (total + per_page - 1) // per_page
        }
        
        return jsonify(result)
        
    except Exception as e:
        print(f"✗ Search API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/students-stats')
def api_students_stats():
    """API endpoint for student statistics"""
    try:
        students = user_profiles.merge(
            user_fatigue[['user', 'fatigue_rate']], 
            on='user', 
            how='left'
        )
        
        students['fatigue_rate'] = students['fatigue_rate'].fillna(0)
        students['risk_level'] = students['fatigue_rate'].apply(
            lambda x: 'high' if x > 0.4 else ('medium' if x > 0.25 else 'low')
        )
        
        # Apply any filters from request
        search_term = request.args.get('search', '').lower()
        risk_filter = request.args.get('risk', '')
        cluster_filter = request.args.get('cluster', '')
        
        if search_term:
            students = students[students['user'].str.lower().str.contains(search_term)]
        if risk_filter:
            students = students[students['risk_level'] == risk_filter]
        if cluster_filter:
            students = students[students['cluster'] == int(cluster_filter)]
        
        # Calculate stats
        stats = {
            'total': len(students),
            'high_risk': len(students[students['risk_level'] == 'high']),
            'medium_risk': len(students[students['risk_level'] == 'medium']),
            'low_risk': len(students[students['risk_level'] == 'low'])
        }
        
        return jsonify(stats)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/student/<user_id>')
def student_detail(user_id):
    """Individual student page"""
    # Get student profile
    profile = user_profiles[user_profiles['user'] == user_id]
    if len(profile) == 0:
        return "Student not found", 404
    
    # Get fatigue info
    fatigue = user_fatigue[user_fatigue['user'] == user_id]
    
    # Get recent sessions
    recent = session_fatigue[session_fatigue['user'] == user_id].sort_values(
        'start_time', ascending=False
    ).head(10)
    
    cluster = int(profile.iloc[0]['cluster'])
    fatigue_rate = float(fatigue.iloc[0]['fatigue_rate']) if len(fatigue) > 0 else 0
    
    # Generate recommendations
    recommendations = []
    if fatigue_rate > 0.5:
        recommendations.append({
            'priority': 'high',
            'icon': '🛑',
            'title': 'High Fatigue Detected',
            'message': 'Student shows fatigue in 50%+ of sessions. Encourage breaks every 20-30 minutes.'
        })
    elif fatigue_rate > 0.3:
        recommendations.append({
            'priority': 'medium',
            'icon': '⏱️',
            'title': 'Monitor Session Length',
            'message': 'Suggest shorter, focused study periods of 30 minutes.'
        })
    
    if cluster == 0:  # Rapid Guessers
        recommendations.append({
            'priority': 'medium',
            'icon': '🎯',
            'title': 'Encourage Thoughtful Responses',
            'message': 'Implement minimum time requirements or reflection prompts.'
        })
    elif cluster == 2:  # Persistent Strivers
        recommendations.append({
            'priority': 'medium',
            'icon': '🤝',
            'title': 'Provide Scaffolding',
            'message': 'Offer hints or worked examples for support.'
        })
    elif cluster == 3:  # Efficient Experts
        recommendations.append({
            'priority': 'low',
            'icon': '🚀',
            'title': 'Increase Difficulty',
            'message': 'Consider advanced materials to maintain engagement.'
        })
    
    student_data = {
        'user_id': user_id,
        'cluster': cluster,
        'profile': PROFILES.get(cluster, {}),
        'fatigue_rate': fatigue_rate,
        'risk_level': 'high' if fatigue_rate > 0.4 else ('medium' if fatigue_rate > 0.25 else 'low'),
        'recommendations': recommendations,
        'recent_sessions': recent.to_dict('records')
    }
    
    return render_template('student_detail.html', student=student_data)

# ============================================================
# API ENDPOINTS (For Charts)
# ============================================================

@app.route('/api/strategy-distribution')
def api_strategy_distribution():
    """Get strategy profile distribution for chart"""
    distribution = user_profiles['cluster'].value_counts().sort_index()
    
    result = []
    for cluster, count in distribution.items():
        profile = PROFILES.get(cluster, {})
        result.append({
            'cluster': int(cluster),
            'name': profile.get('name', f'Cluster {cluster}'),
            'count': int(count),
            'color': profile.get('color', '#cccccc'),
            'icon': profile.get('icon', '📊')
        })
    
    return jsonify(result)

@app.route('/api/weekly-trends')
def api_weekly_trends():
    """Get weekly trends for chart"""
    weekly = session_fatigue.groupby('week').agg({
        'session': 'count',
        'fatigued': 'mean',
        'overall_accuracy': 'mean'
    }).reset_index()
    
    return jsonify({
        'weeks': weekly['week'].tolist(),
        'sessions': weekly['session'].tolist(),
        'fatigue_rate': (weekly['fatigued'] * 100).round(1).tolist(),
        'accuracy': (weekly['overall_accuracy'] * 100).round(1).tolist()
    })






# ============================================================
# RUN THE APP
# ============================================================


if __name__ == '__main__':
    print("\n" + "="*50)
    print("🎓 Learning Analytics Dashboard")
    print("="*50)
    print("\n✓ Server starting...")
    print("✓ Open your browser and go to:")
    print("  → http://localhost:5000")
    print("\nPress Ctrl+C to stop the server\n")
    
    app.run(debug=True, port=5000)
    