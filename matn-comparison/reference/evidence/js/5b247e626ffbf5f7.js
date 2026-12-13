/**
 * Localnotaire Smart Assistant & Knowledge Hub (المساعد الذكي)
 * Powered by jQuery 2.1+ / Bootstrap 3
 */

(function($) {
    'use strict';

    var AIAssistant = {
        history: [],
        isLoading: false,

        init: function() {
            this.loadHistory();
            this.bindEvents();
            this.renderInitialUI();
        },

        loadHistory: function() {
            try {
                var stored = sessionStorage.getItem('notaire_ai_history');
                if (stored) {
                    this.history = JSON.parse(stored);
                }
            } catch(e) {
                this.history = [];
            }
        },

        saveHistory: function() {
            try {
                sessionStorage.setItem('notaire_ai_history', JSON.stringify(this.history));
            } catch(e) {}
        },

        bindEvents: function() {
            var self = this;

            // Toggle floating widget
            $(document).on('click', '.js-toggle-ai-widget', function(e) {
                e.preventDefault();
                $('#ai-assistant-drawer').toggleClass('open');
                if ($('#ai-assistant-drawer').hasClass('open')) {
                    $('#ai-widget-input').focus();
                    self.scrollToBottom('#ai-widget-messages');
                }
            });

            // Close button
            $(document).on('click', '.js-close-ai-widget', function(e) {
                e.preventDefault();
                $('#ai-assistant-drawer').removeClass('open');
            });

            // Send message from Widget
            $(document).on('submit', '#ai-widget-form', function(e) {
                e.preventDefault();
                var query = $.trim($('#ai-widget-input').val());
                if (!query || self.isLoading) return;
                $('#ai-widget-input').val('');
                self.sendMessage(query, '#ai-widget-messages');
            });

            // Send message from Dedicated Hub Page
            $(document).on('submit', '#ai-hub-form', function(e) {
                e.preventDefault();
                var query = $.trim($('#ai-hub-input').val());
                if (!query || self.isLoading) return;
                $('#ai-hub-input').val('');
                self.sendMessage(query, '#ai-hub-messages');
            });

            // Click quick chips
            $(document).on('click', '.ai-chip-btn', function(e) {
                e.preventDefault();
                var text = $(this).data('query') || $(this).text();
                if ($('#ai-hub-messages').length) {
                    self.sendMessage(text, '#ai-hub-messages');
                } else {
                    if (!$('#ai-assistant-drawer').hasClass('open')) {
                        $('#ai-assistant-drawer').addClass('open');
                    }
                    self.sendMessage(text, '#ai-widget-messages');
                }
            });

            // Video card modal trigger
            $(document).on('click', '.js-play-ai-video', function(e) {
                e.preventDefault();
                var videoId = $(this).data('video-id');
                var videoTitle = $(this).data('video-title') || 'فيديو شرح الأكاديمية';
                self.openVideoModal(videoId, videoTitle);
            });

            // Keyboard shortcut: Alt+K or Ctrl+/
            $(document).on('keydown', function(e) {
                if ((e.altKey && e.keyCode === 75) || (e.ctrlKey && e.keyCode === 191)) {
                    e.preventDefault();
                    $('#ai-assistant-drawer').toggleClass('open');
                    if ($('#ai-assistant-drawer').hasClass('open')) {
                        $('#ai-widget-input').focus();
                        self.scrollToBottom('#ai-widget-messages');
                    }
                }
            });

            // Reset conversation
            $(document).on('click', '.js-reset-ai-chat', function(e) {
                e.preventDefault();
                self.history = [];
                self.saveHistory();
                self.renderWelcomeMessage('#ai-widget-messages');
                if ($('#ai-hub-messages').length) {
                    self.renderWelcomeMessage('#ai-hub-messages');
                }
            });
        },

        renderInitialUI: function() {
            // Render history into floating widget if present
            if ($('#ai-widget-messages').length) {
                if (this.history.length === 0) {
                    this.renderWelcomeMessage('#ai-widget-messages');
                } else {
                    this.renderHistory('#ai-widget-messages');
                }
            }

            // Render history into dedicated Hub page if present
            if ($('#ai-hub-messages').length) {
                if (this.history.length === 0) {
                    this.renderWelcomeMessage('#ai-hub-messages');
                } else {
                    this.renderHistory('#ai-hub-messages');
                }
            }
        },

        renderWelcomeMessage: function(containerSelector) {
            var welcomeHtml = '<div class="ai-msg-bubble ai-msg-bot">' +
                '<div class="ai-bot-avatar"><i class="fa fa-magic"></i></div>' +
                '<div class="ai-msg-content">' +
                '<p><strong>أهلاً بحضرتكم في المساعد الذكي لنظام Notaire.Local.</strong></p>' +
                '<p>يمكنني إرشادكم خطوة بخطوة حول تحرير العقود، قارئ البطاقات البيومترية ACTA، حساب المواريث والمناسخات، المحاسبة التوثيقية، وتحديثات النظام.</p>' +
                '<div class="ai-chips-container">' +
                '<button type="button" class="btn btn-default btn-xs ai-chip-btn" data-query="كيف أقرأ بطاقة التعريف البيومترية ACTA؟"><i class="fa fa-id-card-o"></i> قراءة بطاقة ACTA</button>' +
                '<button type="button" class="btn btn-default btn-xs ai-chip-btn" data-query="كيف أقوم بحساب وتوزيع التركة والمناسخات؟"><i class="fa fa-sitemap"></i> حساب المواريث والمناسخات</button>' +
                '<button type="button" class="btn btn-default btn-xs ai-chip-btn" data-query="كيف أعد وأطبع وصولات الأتعاب والمحاسبة؟"><i class="fa fa-money"></i> وصولات الأتعاب والمحاسبة</button>' +
                '<button type="button" class="btn btn-default btn-xs ai-chip-btn" data-query="طريقة تحرير وفهرسة العقود وقوالب Markdown"><i class="fa fa-file-text-o"></i> تحرير وفهرسة العقود</button>' +
                '</div>' +
                '</div>' +
                '</div>';
            $(containerSelector).html(welcomeHtml);
        },

        renderHistory: function(containerSelector) {
            var html = '';
            for (var i = 0; i < this.history.length; i++) {
                var item = this.history[i];
                if (item.role === 'user') {
                    html += '<div class="ai-msg-bubble ai-msg-user">' +
                        '<div class="ai-msg-content">' + this.escapeHtml(item.content) + '</div>' +
                        '</div>';
                } else {
                    html += '<div class="ai-msg-bubble ai-msg-bot">' +
                        '<div class="ai-bot-avatar"><i class="fa fa-magic"></i></div>' +
                        '<div class="ai-msg-content">' + this.formatMarkdown(item.content);
                    if (item.videos && item.videos.length > 0) {
                        html += this.renderVideoCards(item.videos);
                    }
                    html += '</div></div>';
                }
            }
            $(containerSelector).html(html);
            this.scrollToBottom(containerSelector);
        },

        sendMessage: function(query, containerSelector) {
            var self = this;
            if (self.isLoading) return;

            // Append User Message
            var userHtml = '<div class="ai-msg-bubble ai-msg-user">' +
                '<div class="ai-msg-content">' + self.escapeHtml(query) + '</div>' +
                '</div>';
            $(containerSelector).append(userHtml);

            // Append Loading Indicator
            var loadingHtml = '<div class="ai-msg-bubble ai-msg-bot ai-msg-loading" id="ai-typing-indicator">' +
                '<div class="ai-bot-avatar"><i class="fa fa-magic fa-spin"></i></div>' +
                '<div class="ai-msg-content"><div class="ai-typing-dots"><span></span><span></span><span></span></div></div>' +
                '</div>';
            $(containerSelector).append(loadingHtml);
            self.scrollToBottom(containerSelector);

            self.isLoading = true;

            // Save user message to history
            self.history.push({ role: 'user', content: query });

            $.ajax({
                url: 'ajax/ai_assistant.php',
                type: 'POST',
                dataType: 'json',
                data: {
                    query: query,
                    history: JSON.stringify(self.history.slice(-8))
                },
                success: function(res) {
                    $('#ai-typing-indicator').remove();
                    self.isLoading = false;

                    if (res && res.status === 'success') {
                        var replyText = res.reply_text || '';
                        var videoSources = res.video_sources || [];

                        var botHtml = '<div class="ai-msg-bubble ai-msg-bot">' +
                            '<div class="ai-bot-avatar"><i class="fa fa-magic"></i></div>' +
                            '<div class="ai-msg-content">' + self.formatMarkdown(replyText);

                        if (videoSources.length > 0) {
                            botHtml += self.renderVideoCards(videoSources);
                        }

                        botHtml += '</div></div>';
                        $(containerSelector).append(botHtml);

                        self.history.push({
                            role: 'assistant',
                            content: replyText,
                            videos: videoSources
                        });
                        self.saveHistory();
                    } else {
                        var errText = (res && res.message) ? res.message : 'عذراً، حدث خطأ أثناء معالجة الطلب.';
                        var errHtml = '<div class="ai-msg-bubble ai-msg-bot">' +
                            '<div class="ai-bot-avatar"><i class="fa fa-exclamation-triangle"></i></div>' +
                            '<div class="ai-msg-content"><p class="text-danger">' + self.escapeHtml(errText) + '</p></div>' +
                            '</div>';
                        $(containerSelector).append(errHtml);
                    }
                    self.scrollToBottom(containerSelector);
                },
                error: function() {
                    $('#ai-typing-indicator').remove();
                    self.isLoading = false;
                    var errHtml = '<div class="ai-msg-bubble ai-msg-bot">' +
                        '<div class="ai-bot-avatar"><i class="fa fa-exclamation-triangle"></i></div>' +
                        '<div class="ai-msg-content"><p class="text-danger">تعذر الاتصال بخادم المساعد الذكي. يرجى التحقق من اتصال الإنترنت والمحاولة مرة أخرى.</p></div>' +
                        '</div>';
                    $(containerSelector).append(errHtml);
                    self.scrollToBottom(containerSelector);
                }
            });
        },

        renderVideoCards: function(videos) {
            var html = '<div class="ai-video-cards-wrapper"><div class="ai-video-cards-title"><i class="fa fa-youtube-play text-danger"></i> شروحات الأكاديمية المرتبطة:</div><div class="row ai-video-grid">';
            for (var i = 0; i < videos.length; i++) {
                var v = videos[i];
                var thumb = 'https://img.youtube.com/vi/' + v.id + '/mqdefault.jpg';
                html += '<div class="col-xs-12 col-sm-6 ai-video-col">' +
                    '<div class="ai-video-card js-play-ai-video" data-video-id="' + v.id + '" data-video-title="' + this.escapeHtml(v.title) + '">' +
                    '<div class="ai-video-thumb-wrap">' +
                    '<img src="' + thumb + '" alt="' + this.escapeHtml(v.title) + '" class="ai-video-thumb" />' +
                    '<div class="ai-video-play-btn"><i class="fa fa-play"></i></div>' +
                    '</div>' +
                    '<div class="ai-video-card-title">' + this.escapeHtml(v.title) + '</div>' +
                    '</div>' +
                    '</div>';
            }
            html += '</div></div>';
            return html;
        },

        openVideoModal: function(videoId, title) {
            var embedUrl = 'https://www.youtube.com/embed/' + videoId + '?autoplay=1&rel=0';
            var modalHtml = '<div class="modal fade" id="aiVideoModal" tabindex="-1" role="dialog" aria-hidden="true">' +
                '<div class="modal-dialog modal-lg">' +
                '<div class="modal-content">' +
                '<div class="modal-header">' +
                '<button type="button" class="close" data-dismiss="modal" aria-hidden="true">&times;</button>' +
                '<h4 class="modal-title"><i class="fa fa-youtube-play text-danger"></i> ' + this.escapeHtml(title) + '</h4>' +
                '</div>' +
                '<div class="modal-body" style="padding: 0; background: #000;">' +
                '<div class="embed-responsive embed-responsive-16by9">' +
                '<iframe class="embed-responsive-item" src="' + embedUrl + '" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>' +
                '</div>' +
                '</div>' +
                '<div class="modal-footer">' +
                '<a href="https://youtu.be/' + videoId + '" target="_blank" class="btn btn-default btn-sm"><i class="fa fa-external-link"></i> فتح على YouTube</a>' +
                '<button type="button" class="btn btn-primary btn-sm" data-dismiss="modal">إغلاق</button>' +
                '</div>' +
                '</div>' +
                '</div>' +
                '</div>';

            $('#aiVideoModal').remove();
            $('body').append(modalHtml);
            $('#aiVideoModal').modal('show');
            $('#aiVideoModal').on('hidden.bs.modal', function() {
                $(this).remove();
            });
        },

        formatMarkdown: function(text) {
            if (!text) return '';
            var s = this.escapeHtml(text);

            // Bold
            s = s.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
            // Italic
            s = s.replace(/\*(.*?)\*/g, '<em>$1</em>');
            // Headings
            s = s.replace(/^### (.*$)/gim, '<h5 class="ai-heading-3">$1</h5>');
            s = s.replace(/^## (.*$)/gim, '<h4 class="ai-heading-2">$1</h4>');
            s = s.replace(/^# (.*$)/gim, '<h3 class="ai-heading-1">$1</h3>');

            // Unordered list items
            s = s.replace(/^\s*[\-\*]\s+(.*$)/gim, '<li class="ai-li">$1</li>');
            s = s.replace(/(<li class="ai-li">.*<\/li>)/gms, '<ul class="ai-ul">$1</ul>');

            // Numbered list items
            s = s.replace(/^\s*(\d+)\.\s+(.*$)/gim, '<li class="ai-oli">$2</li>');

            // Paragraphs and newlines
            s = s.replace(/\n\n/g, '<br/><br/>');
            s = s.replace(/\n/g, '<br/>');

            return s;
        },

        escapeHtml: function(string) {
            var entityMap = {
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#39;'
            };
            return String(string).replace(/[&<>"']/g, function (s) {
                return entityMap[s];
            });
        },

        scrollToBottom: function(selector) {
            var el = $(selector);
            if (el.length) {
                el.scrollTop(el[0].scrollHeight);
            }
        }
    };

    // Initialize on page load
    window.addEventListener('load', function() {
        AIAssistant.init();
    });

    window.AIAssistant = AIAssistant;

})(jQuery);
