$(document).ready(function () {

	/************************
	/*	LAYOUT
	/************************/

	// set minimum height for content wrapper
	$(window).bind("load resize scroll", function () {
		calculateContentMinHeight();
	});

	function calculateContentMinHeight() {
		$('#main-content-wrapper').css('min-height', $('#left-sidebar').height());
	}

	function calculateContentMinHeightright() {
		$('#main-content-wrapper').css('min-height', $('#right-sidebar').height());
	}


	/************************
	/*	MAIN NAVIGATION
	/************************/

	$('.main-menu .js-sub-menu-toggle').on('click', function (e) {

		e.preventDefault();

		$li = $(this).parent('li');
		if (!$li.hasClass('active')) {
			$li.find(' > a .toggle-icon').removeClass('fa-angle-right').addClass('fa-angle-down');
			$li.addClass('active');
			$li.find('ul.sub-menu')
				.slideDown(300);
		}
		else {
			$li.find(' > a .toggle-icon').removeClass('fa-angle-down').addClass('fa-angle-right');
			$li.removeClass('active');
			$li.find('ul.sub-menu')
				.slideUp(300);
		}
	});

	// checking for minified left sidebar
	checkMinified();

	$('.js-toggle-minified').on('click', function () {
		if (!$('.left-sidebar').hasClass('minified')) {
			$('.left-sidebar').addClass('minified');
			$('.content-wrapper').addClass('expanded');

		} else {
			$('.left-sidebar').removeClass('minified');
			$('.content-wrapper').removeClass('expanded');
		}

		checkMinified();
	});

	function checkMinified() {
		if (!$('.left-sidebar').hasClass('minified')) {
			setTimeout(function () {
				$('.left-sidebar .sub-menu.open')
					.css('display', 'block')
					.css('overflow', 'visible')
					.siblings('.js-sub-menu-toggle').find('.toggle-icon').removeClass('fa-angle-left').addClass('fa-angle-down');
			}, 200);
			$('.main-menu > li > a > .text').animate({
				opacity: 1
			}, 1000);
		} else {
			$('.left-sidebar .sub-menu.open')
				.css('display', 'none')
				.css('overflow', 'hidden');
			$('.main-menu > li > a > .text').animate({
				opacity: 0
			}, 200);
		}
	}

	$('.toggle-sidebar-collapse').on('click', function () {
		if ($(window).width() < 992) {
			// use float sidebar
			if (!$('.left-sidebar').hasClass('sidebar-float-active')) {
				$('.left-sidebar').addClass('sidebar-float-active');
			} else {
				$('.left-sidebar').removeClass('sidebar-float-active');
			}
		} else {
			// use collapsed sidebar
			if (!$('.left-sidebar').hasClass('sidebar-hide-left')) {
				$('.left-sidebar').addClass('sidebar-hide-left');
				$('.content-wrapper').addClass('expanded-full');
			} else {
				$('.left-sidebar').removeClass('sidebar-hide-left');
				$('.content-wrapper').removeClass('expanded-full');
			}
		}
	});

	$(window).bind("load resize", determineSidebar);

	function determineSidebar() {

		if ($(window).width() < 992) {
			$('body').addClass('sidebar-float');

		} else {
			$('body').removeClass('sidebar-float');
		}
	}

	// main responsive nav toggle
	$('.main-nav-toggle').clickToggle(
		function () {
			$('.left-sidebar').slideDown(300)
		},
		function () {
			$('.left-sidebar').slideUp(300);
		}
	);

	// slimscroll left navigation
	if ($('body.sidebar-fixed').length > 0) {
		$('body.sidebar-fixed .sidebar-scroll').slimScroll({
			height: '100%',
			wheelStep: 5,
			position: 'left',
		});
	}


	//*******************************************
	/*	LIVE SEARCH
	/********************************************/

	$mainContentCopy = $('.main-content').clone();
	$('.searchbox input[type="search"]').keydown(function (e) {
		var $this = $(this);

		setTimeout(function () {
			var query = $this.val();

			if (query.length > 2) {
				var regex = new RegExp(query, "i");
				var filteredWidget = [];

				$('.widget-header h3').each(function (index, el) {
					var matches = $(this).text().match(regex);

					if (matches != "" && matches != null) {
						filteredWidget.push($(this).parents('.widget'));
					}
				});

				if (filteredWidget.length > 0) {
					$('.main-content .widget').hide();
					$.each(filteredWidget, function (key, widget) {
						widget.show();
					});
				} else {
					console.log('widget not found');
				}
			} else {
				$('.main-content .widget').show();
			}
		}, 0);
	});

	// widget remove
	$('.widget .btn-remove').click(function (e) {

		e.preventDefault();
		$(this).parents('.widget').fadeOut(300, function () {
			$(this).remove();
		});
	});

	// widget toggle expand
	var affectedElement = $('.widget-content');

	$('.widget .btn-toggle-expand').clickToggle(
		function (e) {
			e.preventDefault();

			// if has scroll
			if ($(this).parents('.widget').find('.slimScrollDiv').length > 0) {
				affectedElement = $('.slimScrollDiv');
			}

			$(this).parents('.widget').find(affectedElement).slideUp(300);
			$(this).find('i.fa-chevron-up').toggleClass('fa-chevron-down');
		},
		function (e) {
			e.preventDefault();

			// if has scroll
			if ($(this).parents('.widget').find('.slimScrollDiv').length > 0) {
				affectedElement = $('.slimScrollDiv');
			}

			$(this).parents('.widget').find(affectedElement).slideDown(300);
			$(this).find('i.fa-chevron-up').toggleClass('fa-chevron-down');
		}
	);

	// widget focus
	$('.widget .btn-focus').clickToggle(
		function (e) {
			e.preventDefault();
			$(this).find('i.fa-eye').toggleClass('fa-eye-slash');
			$(this).parents('.widget').find('.btn-remove').addClass('link-disabled');
			$(this).parents('.widget').addClass('widget-focus-enabled');
			$('body').addClass('focus-mode');
			$('<div id="focus-overlay"></div>').hide().appendTo('body').fadeIn(300);

		},
		function (e) {
			e.preventDefault();
			$theWidget = $(this).parents('.widget');

			$(this).find('i.fa-eye').toggleClass('fa-eye-slash');
			$theWidget.find('.btn-remove').removeClass('link-disabled');
			$('body').removeClass('focus-mode');
			$('body').find('#focus-overlay').fadeOut(function () {
				$(this).remove();
				$theWidget.removeClass('widget-focus-enabled');
			});
		}
	);

	/************************
	/*	BOOTSTRAP TOOLTIP
	/************************/

	$('body').tooltip({
		selector: "[data-toggle=tooltip]",
		container: "body"
	});


	/************************
	/*	BOOTSTRAP ALERT
	/************************/

	$('.alert .close').click(function (e) {
		e.preventDefault();
		$(this).parents('.alert').fadeOut(300);
	});


	/************************
	/*	BOOTSTRAP POPOVER
	/************************/

	// $('.btn-help').popover({
	// 	container: 'body',
	// 	placement: 'top',
	// 	html: true,
	// 	trigger: 'hover',
	// 	title: '<i class="fa fa-book"></i> Quick Help',
	// 	content: "Help summary goes here. Options can be passed via data attributes <code>data-</code> or JavaScript. You can change the popover trigger to 'click' instead of 'hover'."
	// });

	$('.btn-boal').popover({
		container: 'body',
		placement: 'top',
		html: true,
		trigger: 'hover',
		title: '<i class="fa fa-book"></i> إجراء BOAL',
		content: "تفعيل هذا الإجراء سيساعد في تنظيم باقي إجراءات العقد، وكذا تذكير فريق العمل بالإجراء بشكل مستمر."
	});

	$('.btn-cadastre').popover({
		container: 'body',
		placement: 'top',
		html: true,
		trigger: 'hover',
		title: '<i class="fa fa-book"></i> إجراءات مسح الأراضي',
		content: "تفعيل هذا الإجراء سيساعد في تنظيم باقي إجراءات العقد وأرشيفه، وكذا تذكير فريق العمل بالإجراءات الإضافية إن وجدت."
	});

	$('.btn-client-account').popover({
		container: 'body',
		placement: 'top',
		html: true,
		trigger: 'hover',
		title: '<i class="fa fa-book"></i> أرصدة المرحلة لحساب الزبائن',
		content: ""
	});

	$('.btn-husab-novalide').popover({
		container: 'body',
		placement: 'top',
		html: true,
		trigger: 'hover',
		title: '<i class="fa fa-book"></i> حساب غير معتمد',
		content: "<small>الحساب غير المعتمد هو تكاليف العقد التي تمت فهرستها ولم يتم تأكيدها من صفحة قبض المصاريف، تسمح هذه العملية بمراجعة المعلومات المدرجة. <b>إضغط على الشارة الحمراء من الأجل التحول مباشرة إلى صفحة قبض المصاريف</b> وبالتحديد على السطر الواجب تأكيده. </small>"
	});

	$('.btn-navig-time-info').popover({
		container: 'body',
		placement: 'bottom',
		html: true,
		trigger: 'hover',
		title: '<i class="fa fa-book"></i> حول الرزنامة التلقائية',
		content: "<small>يتم إظهار في هذه القائمة سوى الشهور والسنوات التي تمت فيها عمليات فعلية على مستوى الفهرس، الإستقبال، حالات التسجيل، والودائع والصكوك في حسابي المكتب والزبائن.</small>"
	});


	$('.popover-archive').popover({
		html: true,
		placement: 'top',
		trigger: 'focus',
		title: '<span style="color:red;"><i class="fa fa-circle"></i> لا يوجد ملف خاص بالعقد</span>',
		content: '<small>يمكن حفظ وتحميل بشكل مباشر مختلف ملفات العقد الذي تم حفظها في قسم "<a href="/archive" target="_blank" >أرشيف العقود</a>" من طرف مختلف المستخدمين والأجهزة في مكان واحد.<br>ما يساهم في تنظيم عمل فريق العمل، وسهولة الوصول للملفات.</small>'
	});

	$('.demo-popover1 #popover-hover').popover({
		html: true,
		title: '<i class="fa fa-cogs"></i> كيفية حساب تكلفة العقد',
		trigger: 'hover',
		content: 'حسب التعريفة الرسمية لأتعاب الموثق الملحق بالمرسوم التنفيذي رقم 08-243، وقانون التسجيل، كما يمكن التحكم في تفاصيل الحسابات من صفحة خصائص العقود.'
	});

	$('#popover-hover-sendmail').popover({
		html: true,
		title: '<i class="fa fa-envelope"></i> إرسال بريد إلكتروني',
		trigger: 'focus',
		content: 'يسمح نظام الموثق بإرسال بريد إلكتروني إلى أعضاء المكتب بمختلف المعلومات التي يمكن مشاركتها، في حالة عدم ظهور المستخدم المراد مراستله فهذا يعني أنه لم يقم بإدراج بريده الإلكتروني في <a href="/profile">الملف الشخصي</a>'
	});

	$('.demo-popover2 .btn').popover();
	/*****************************
	/*	WIDGET WITH AJAX ENABLE
	/*****************************/

	$('.widget-header-toolbar .btn-ajax').click(function (e) {
		e.preventDefault();
		$theButton = $(this);

		$.ajax({
			url: 'ajax/widget-ajax.php',
			type: 'POST',
			dataType: 'json',
			cache: false,
			beforeSend: function () {
				$theButton.prop('disabled', true);
				$theButton.find('i').removeClass().addClass('fa fa-spinner fa-spin');
				$theButton.find('span').text('Loading...');
			},
			success: function (data, textStatus, XMLHttpRequest) {

				setTimeout(function () {
					getResponseAction($theButton, data['msg'])
				}, 1000);
				/* setTimeout is used for demo purpose only */

			},
			error: function (XMLHttpRequest, textStatus, errorThrown) {
				console.log("AJAX ERROR: \n" + errorThrown);
			}
		});
	});

	function getResponseAction(theButton, msg) {
		$('.widget-ajax .alert').removeClass('alert-info').addClass('alert-success')
			.find('span').text(msg);
		$('.widget-ajax .alert').find('i').removeClass().addClass('fa fa-check-circle');
		theButton.prop('disabled', false);
		theButton.find('i').removeClass().addClass('fa fa-floppy-o');
		theButton.find('span').text('Update');
	}


	//*******************************************
	/*	WIDGET QUICK NOTE
	/********************************************/

	if ($('.quick-note-create').length > 0) {
		$('.quick-note-create textarea, .quick-note-create input').focusin(function () {
			$(this).attr('rows', 7);
			$('.quick-note-create').find('.widget-footer').show();
		});

		$('.quick-note-create').focusout(function () {
			//$(this).find('textarea').attr('rows', 1);
		});
	}

	// if($('.quick-note-saved').length > 0) {
	// 	$('.quick-note-saved').click( function() {
	// 		$('#quick-note-modal').modal();
	// 	});
	// }

	if ($('.quick-note-saved').length > 0) {
		$('.quick-note-saved').click(function () {
			////// A
			$(".quick-note-insert .inputs").html('');
			var id = $(this).data('id');
			var title = $('#act_clauses_titre_' + id).html();
			var clause = $('#act_clauses_clause_' + id).html();
			$.ajax({
				url: 'ajax/update_clause_draft.php',
				type: 'POST',
				dataType: 'json',
				cache: false,
				data: { id: id, title: title, clause: clause },
				success: function (data, textStatus, XMLHttpRequest) {
					//var id = data.id;
					$(".quick-note-insert .inputs").html(data.inputs);
					$(".quick-note-insert input[name='note_content']").val(data.clause);
					$(".quick-note-insert input[name='title']").val(data.title);
					$("#quick-note-modal").modal();
					$('.inputs #multiselect2').multiselect({
						maxHeight: 300
					});
				}
			});
		});
	}

	if ($('.quick-note-insert').length > 0) {
		$('.quick-note-insert .btn-save').click(function () {
			var clause = $('.quick-note-insert textarea').val();
			var title = $(".quick-note-insert input[name='title']").val();
			var draft_id = $(".quick-note-insert input[name='draft_id']").val();
			$.ajax({
				url: 'ajax/new_clause_draft.php',
				type: 'POST',
				dataType: 'json',
				cache: false,
				data: { act_clause_brouillon_title: title, act_clause_brouillon_c: clause, act_clause_brouillon_bid: draft_id },
				// beforeSend: function(){
				// 	$status.find('.loading').fadeIn(300);
				// },
				success: function (data, textStatus, XMLHttpRequest) {
					var id = data.id;
					$(".todo-list").append('<li class="act_single_clause" id="clause_' + id + '"><span class="list-control"><span class="handle"><i class="fa fa-bars"></i></span></span><p><strong class="act_title_clause">' + title + '</strong><span class="label"><a href="#" title="Remove" class="btn-borderless btn-remove"><i class="fa fa-times"></i> سحب</a></span><span class="short-description act_contenu_clause">' + clause + '</span></p></li>');
					$('#quick-note-modal').modal('hide');
				},
				// error: function( XMLHttpRequest, textStatus, errorThrown ) {
				// 	$status.find('span').hide();
				// 	$status.find('.failed').addClass('active');
				// 	console.log("AJAX ERROR: \n" + errorThrown);
				// }
			});
		});
	}

	//////////////////////////////////////// 


	// جلب الفقرة النموذجية
	if ($('.update_act_clause').length > 0) {
		$('.update_act_clause').click(function () {
			var id = $(this).data('actclauseid');
			$.ajax({
				url: 'ajax/get_model_clause.php',
				type: 'POST',
				dataType: 'json',
				cache: false,
				data: { id: id },
				success: function (data, textStatus, XMLHttpRequest) {
					$('#textarea_model_update_act_clause').val(data.text);
					$('#textarea_model_update_act_id').val(data.id);
				},
			});
			$('#update_act_clause').modal();
			return false;
		});
	}
	// تحديث الفقرة النموذجية
	if ($('.open-clause-insert').length > 0) {
		$('.open-clause-insert .btn-save').click(function () {
			var clause = $('.open-clause-insert textarea').val();
			var title = $(".open-clause-insert input[name='title']").val();
			var clause_id = $(".open-clause-insert input[name='clause_id']").val();
			var act_clauses_doucment = $('.open-clause-insert input[name="act_clauses_doucment"]:checked').length > 0;
			$.ajax({
				url: 'ajax/edit_clause.php',
				type: 'POST',
				dataType: 'json',
				cache: false,
				data: { act_clauses_titre: title, act_clauses_clause: clause, act_clauses_id: clause_id, act_clauses_doucment: act_clauses_doucment },
				success: function (data, textStatus, XMLHttpRequest) {
					$('#open-clause-modal, #update_act_clause').modal('hide');
					$('#act_clauses_titre_' + clause_id).html(title);
					$('#act_clauses_clause_' + clause_id).html(clause);
				},
			});
		});
	}

	if ($('.open-clause-insert').length > 0) {
		$('.open-clause-insert .btn-remove').click(function () {
			var clause_id = $(".open-clause-insert input[name='clause_id']").val();
			c = confirm('هل أنت متأكد من رغبتك في حذف هذا البند؟');
			if (c == true) {
				$.ajax({
					url: 'ajax/remove_clause.php',
					type: 'POST',
					dataType: 'json',
					cache: false,
					data: { act_clauses_id: clause_id },
					success: function (data, textStatus, XMLHttpRequest) {
						location.reload();
					},
				});
			}
		});
	}








	// if($('.act_single_clause').length > 0) {
	// 	$('.act_single_clause .btn-remove').click( function() {
	// 		alert('remove clause');
	// 		$('#clause_55').hide();
	// 	});
	// }


	//*******************************************
	/*	WIDGET SLIM SCROLL
	/********************************************/

	if ($('.widget-scrolling').length > 0) {
		$('.widget-scrolling .widget-content').slimScroll({
			height: '410px',
			wheelStep: 5,
			position: 'left',
			alwaysVisible: true,
		});
	}


	//*******************************************
	/*	WIDGET WITH AJAX STATE
	/********************************************/

	if ($('#btn-ajax-state').length > 0) {
		$('#btn-ajax-state').click(function () {
			$statusPlaceholder = $(this).parents('.widget').find('.process-status');
			ajaxCallToDo($statusPlaceholder);
		});
	}


	/**************************************
	/*	MULTISELECT/SINGLESELECT DROPDOWN
	/**************************************/

	if ($('.widget-header .multiselect').length > 0) {

		$('.widget-header .multiselect').multiselect({
			dropRight: true,
			buttonClass: 'btn btn-warning btn-sm'
		});
	}


	//*******************************************
	/*	DASHBOARD REMINDER
	/********************************************/

	if ($('.today-reminder').length > 0) {
		var count = 0;
		var timer;
		var ringSound = new Audio();

		if (navigator.userAgent.match("Firefox/")) {
			ringSound.src = "assets/audio/bell-ringing.ogg";
		} else {
			ringSound.src = "assets/audio/bell-ringing.mp3";
		}

		function ringIt() {
			if (count < 3) { // adjust it with the css ring animation at .today-reminder

				// sound setting saved on localStorage as 0 or 1, by default sound on (null value on localStorage)
				$globalVolume = localStorage.getItem('global-volume');

				if (($globalVolume == null || $globalVolume == '1')) {
					ringSound.play();
				}

				timer = setTimeout(ringIt, 8000); // adjust it with the css ring animation at .today-reminder
				count++;
			}
		}

		ringIt();
	}


	//*******************************************
	/*	SWITCH INIT
	/********************************************/

	if ($('.bs-switch').length > 0) {
		$('.bs-switch').bootstrapSwitch();
	}


	//*******************************************
	/*	BOOTSTRAP TOUR
	/********************************************/

	var kingTour = new Tour({
		basePath: "",
		steps: [
			{
				path: "/", // please see documentation for this setting
				element: "#tour-applist",
				title: "قائمة التطبيقات",
				content: "<p>  من هذه القائمة المنظمة في أقسام، تستطيع الوصول لكل تطبيقات نظام الموثق الجزائري بما فيه الإعدادات العامة" +
					" بعضها متاح في العضوية العادي وأخرى متاحة في العضوية الخاصة.</p>" +
					"<p><em>بإمكانك الاستمرار في الجولة بالضغط على زر التالي.</em></p>",
				placement: "top"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-timeline",
				title: "تغيير الفترة الزمنية",
				content: "يمكنك تغيير الفترة الزمنية لكل الجداول، الصفحات والمطبوعات عبر تحديد الشهر المراد عرضه.",
				placement: "bottom"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-settings",
				title: "التحكم في النظام",
				content: "في خلال القائمة التالية يمكنك التحكم في النظام بشكل كامل سواء المعلومات، نوع المحاسبة، اضافة أعضاء ...الخ",
				placement: "bottom"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-searchbox",
				title: "محرك البحث",
				content: "خاصية محرك البحث في نظام الموثق الجزائري Notaire.Local تسمح بالوصول السريع لكل المعلومات التي لها علاقة بكلمة البحث				فمثلا: عند استقبال زبون، بمجرد ادخال لقبه ... سيمكنك محرك البحث بالوصول لكل عقود الزبون ومعرفة حالتها بكل دقة، كما يمكن الدخول لتفاصيل العقد المحدد لحصول على نظرة شاملة وكاملة.",
				placement: "bottom"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-toaddact",
				title: "فهرس العقود",
				content: "في قسم بطاقة العقود، وبالضغط على هذا الزر بالتحديد يمكنك إدخال العقود الجديدة.",
				placement: "left"
			},
			{
				path: "/lafiche", // please see documentation for this setting
				element: "#tour-addact",
				title: "إضافة عقد جديد",
				content: "بإستعمال الإستمارة أسفله، عليك إدخال العقود أول بأول لتشغيل باقي خصائص النظام تلقائيا حسب نوع كل عقد.",
				placement: "top"
			}, {
				path: "/lafiche", // please see documentation for this setting
				element: "#tour-livehisabact",
				title: "حساب مباشر لمجموع العقد",
				content: "هذا القسم يمكنك من معرف الحساب المحتمل للعقد استناداً للمعلومات المدرجة في الجهة اليمنى، خاصة قيمة العقد.",
				placement: "top"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-tohisab",
				title: "محاسبة العقود",
				content: "يقوم النظام بإجراء الحسابات الخاصة بتكاليف العقود تلقائيا لكن يجب إعتمادها من طرف الموثق قبل تحرير الوصولات أو الفواتير بشكل نهائي..",
				placement: "left"
			}, {
				path: "/hisab_2", // please see documentation for this setting 
				element: "#tour-approvhisab",
				title: "إعتماد الحسابات",
				content: "في هذا العمود عليك إعتماد حسابات العقود. العقود المعتمدة تظهر سطورها باللون الأخضر.",
				placement: "top"
			}, {
				path: "/hisab_2", // please see documentation for this setting tour-approvhisab
				element: "#tour-downwosolat",
				title: "تحميل الوصولات الشهر",
				content: "بعد إعتماد كل حسابات الشهر ستتمكن من تحميل كل الوصولات الشهر دفع واحدة.",
				placement: "top"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#tour-toaddact2etat",
				title: "إرسال العقود للتسجيل",
				content: "عليك البدأ من هنا في كل مرة تود تحرير حالة إرسال العقود لمصالح التسجيل",
				placement: "left"
			}, {
				path: "/regesdact_2", // please see documentation for this setting
				element: "#tour-act2etat",
				title: "تحديد العقود",
				content: "بإمكانك تحديد العقود التي تود إرسالها لمصلحة التسجيل بإختيارها من هذه القائمة التي تمثل العقود التي لا تنتمي لأي حالة إرسال، خاصية الفلترة متوفرة لإستعمال أكثر سلاسة.",
				placement: "right"
			}, {
				path: "/regesdact_2", // please see documentation for this setting
				element: "#tour-createtat",
				title: "إنشاء حالة إرسال",
				content: "بعد تحديد العقود المراد إرسالها، عليك إنشاء الحالة التي ستضمهم وهذا بتحديد تاريخها فقط.",
				placement: "right"
			}, {
				path: "/regesdact_2", // please see documentation for this setting
				element: "#tour-printetat",
				title: "طباعة الحالة",
				content: "يمكنك تحميل حالة الإرسال مباشرة ثم طباعتها بإستعمال الخيار الخاص بالقائمة أسفله، لتكن قد جهزت الوثيقة بخطوات بسيطة.",
				placement: "top"
			},
			{
				path: "/", // please see documentation for this setting tour-howchahr
				element: "#tour-toachahr",
				title: "متابعة الشهر",
				content: "يقوم النظام بشكل تلقائي بالاستناد لأنواع العقود بمساعتك للحصول على نظرة مفصلة عن حالة عملية شهر العقود وهذا بتمكينك من إدخال معلومات كل مرحلة.",
				placement: "left"
			},
			{
				path: "/chahr_2", // please see documentation for this setting tour-howchahr
				element: "#tour-howchahr",
				title: "كيفية الإستعمال",
				content: "بإتباع المراحلة الموضحة أسفله ستتمكن من إستغلال صفحة شهر العقود بالشكل المصممة له.",
				placement: "top"
			},
			{
				path: "/", // please see documentation for this setting tour-howchahr
				element: "#tour-printing",
				title: "مخرجات النظام",
				content: "من هنا تجميع للوثائق التي يمكن تحميلها مباشرة لكي يتم طبعها من خلال نظام الموثق الجزائري. يرجى الانتباه للفترة الزمنية المحدد.",
				placement: "left"
			},
			{
				path: "/", // please see documentation for this setting tour-howchahr
				element: "#tour-knowledge",
				title: "قاعدة المعارف",
				content: "تحتوي قاعدة المعارف على عدد معتبر من المعلومات التي يحتاجها الموثق بشكل مستمر، يتم تحديث هذه القاعدة بشكل دائم. ",
				placement: "left"
			},
			{
				path: "/", // please see documentation for this setting tour-howchahr
				element: "#tour-setting",
				title: "إعدادات النظام",
				content: "في هذا القسم تجد المتغيرات العامة التي تحكم النظام، يرجى ضبطها بعناية للحصول على أداء مثالي.",
				placement: "left"
			},
			{
				path: "/", // please see documentation for this setting
				element: "#start-tour",
				title: "بدء/اعادة الجولة",
				content: "عد لهذا الزر عند رغبتك في <strong>إعادة الجولة</strong>.",
				placement: "bottom",
			}
		],
		template: "<div class='popover tour'> " +
			"<div class='arrow'></div> " +
			"<h3 class='popover-title'></h3>" +
			"<div class='popover-content'></div>" +
			"<div class='popover-navigation'>" +
			"<button class='btn btn-default' data-role='prev'>« سابق</button>" +
			"<button class='btn btn-custom-primary' data-role='next'>تالي »</button>" +
			"<button class='btn btn-default' data-role='end'>إنهاء الجولة</button>" +
			"</div>" +
			"</div>",
		onEnd: function (tour) {
			$('#start-tour').prop('disabled', false);
		}
	});


	/************************
	/*	TOP BAR
	/************************/

	if ($('.top-general-alert').length > 0) {

		if (localStorage.getItem('general-alert') == null) {
			$('.top-general-alert').delay(800).slideDown('medium');
			$('.top-general-alert .close').click(function () {
				$(this).parent().slideUp('fast');
				localStorage.setItem('general-alert', 'closed');
			});
		}
	}

	kingTour.init();

	$('#start-tour').click(function () {
		if (kingTour.ended()) {
			kingTour.restart();
		} else {
			kingTour.start();
		}

		$(this).prop('disabled', true);
	});

	$btnGlobalvol = $('.btn-global-volume');
	$theIcon = $btnGlobalvol.find('i');

	// check global volume setting for each loaded page
	checkGlobalVolume($theIcon, localStorage.getItem('global-volume'));

	$btnGlobalvol.click(function () {
		var currentVolSetting = localStorage.getItem('global-volume');
		// default volume: 1 (on)
		if (currentVolSetting == null || currentVolSetting == "1") {
			localStorage.setItem('global-volume', 0);
		} else {
			localStorage.setItem('global-volume', 1);
		}

		checkGlobalVolume($theIcon, localStorage.getItem('global-volume'));
	}
	);

	function checkGlobalVolume(iconElement, vSetting) {
		if (vSetting == null || vSetting == "1") {
			iconElement.removeClass('fa-volume-off').addClass('fa-volume-up');
		} else {
			iconElement.removeClass('fa-volume-up').addClass('fa-volume-off');
		}
	}


	//*******************************************
	/*	SELECT2
	/********************************************/

	if ($('.select2').length > 0) {
		$('.select2').select2();
	}


	if ($('#open_list').length > 0) {
		var table = $('#open_list').data("table");
		var column = $('#open_list').data("column");

		$("#open_list").select2({
			tags: true,
			placeholder: "إختر من القائمة أو قم بكتابة العنصر ..",
			ajax: {
				url: 'ajax/open_list.php',
				dataType: 'json',
				method: "POST",
				data: { table: table, column: column }
			}
		});
	}

	if ($('.select_regesdact').length > 0) {
		$('.select_regesdact').select2();
	}

	if ($('.select2-multiple').length > 0) {
		$('.select2-multiple').select2();
	}



	///////////
	$('select[name="lescode[]"]').select2({
		language: {
			errorLoading: function () {
				return "لا يمكن تحميل النتائج"
			},
			inputTooLong: function (n) {
				return "يرجى حذف " + (n.input.length - n.maximum) + " حروف"
			},
			inputTooShort: function (n) {
				return "يرجى إضافة " + (n.minimum - n.input.length) + " حروف"
			},
			loadingMore: function () {
				return "جاري تحميل نتائج إضافية..."
			},
			maximumSelected: function (n) {
				return "تستطيع إختيار " + n.maximum + " بنود فقط"
			},
			noResults: function () {
				return "لم يتم العثور على أية نتائج"
			},
			searching: function () {
				return "جاري البحث…"
			},
			removeAllItems: function () {
				return "قم بإزالة كل العناصر"
			}
		},
		tags: false,
		placeholder: "أكتب رمز النشاط او الاسم بالعربية او الفرنسية",
		minimumInputLength: 3,
		ajax: {
			url: 'ajax/nae_list.php',
			dataType: 'json',
			method: "POST",
			data: function (params) {
				var query = {
					search: params.term,
					type: 'nae'
				}

				// Query parameters will be ?search=[term]&type=public
				return query;
			}
		}
	});

	$('select[name="lescode[]"]').on("select2:select", function (evt) {
		var element = evt.params.data.element;
		var $element = $(element);
		$element.detach();
		$(this).append($element);
		$(this).trigger("change");
	});

	//*******************************************
	/*	DRAG & DROP TO-DO LIST
	/********************************************/

	// $('#clause_sortable').sortable({
	// 	revert: true,
	// 	placeholder: "ui-state-highlight",
	// 	handle: '.handle',
	// 	items: "div:not(.clause-disabled)",
	// 	update: function() {
	// 		var $data = $(this).sortable('serialize');
	// 		$.ajax({
	// 			url: 'ajax/clause_draft_position.php',
	// 			type: 'POST',
	// 			dataType: 'json',
	// 			cache: false,
	// 			data: $data,
	// 			success: function( data ) {
	// 				// alert(data.r);
	// 			}
	// 		});
	// 	}
	// });

	if ($('.clause-list').length > 0) {
		$('#dragdrop-clause').sortable({
			revert: true,
			placeholder: "ui-state-highlight",
			handle: '.handle',
			items: "li:not(.clause-disabled)",
			update: function () {
				var $data = $(this).sortable('serialize');
				$.ajax({
					url: 'ajax/clause_draft_position.php',
					type: 'POST',
					dataType: 'json',
					cache: false,
					data: $data,
					success: function (data) {
						// alert(data.r);
					}
				});
			}
		});

		$('.todo-list input').change(function () {
			if ($(this).prop('checked')) {
				$(this).parents('li').addClass('completed');
			} else {
				$(this).parents('li').removeClass('completed');
			}

			$status = $(this).parents('.widget').find('.process-status');
			ajaxCallToDo($status);
		});

		function ajaxCallToDo($data, $status) {
			$.ajax({
				url: 'ajax/widget-ajax.php',
				type: 'POST',
				dataType: 'json',
				cache: false,
				data: $data,
				beforeSend: function () {
					$status.find('.loading').fadeIn(300);
				},
				success: function (data, textStatus, XMLHttpRequest) {

					setTimeout(function () {
						$status.find('span').hide();
						$status.find('.saved').fadeIn(300);
						console.log("AJAX SUCCESS");
					}, 1000);

					setTimeout(function () {
						$status.find('.saved').fadeOut(300);
					}, 2000);
					/* all setTimeout is used for demo purpose only */

				},
				error: function (XMLHttpRequest, textStatus, errorThrown) {
					$status.find('span').hide();
					$status.find('.failed').addClass('active');
					console.log("AJAX ERROR: \n" + errorThrown);
				}
			});
		}
	}

	// function ajaxCallToDo($status) {
	// 	$.ajax({
	// 		url: 'ajax/widget-ajax.php',
	// 		type: 'POST',
	// 		dataType: 'json',
	// 		cache: false,
	// 		beforeSend: function(){
	// 			$status.find('.loading').fadeIn(300);
	// 		},
	// 		success: function( data, textStatus, XMLHttpRequest ) {

	// 			setTimeout( function() {
	// 				$status.find('span').hide();
	// 				$status.find('.saved').fadeIn(300);
	// 				console.log("AJAX SUCCESS");
	// 			}, 1000 );

	// 			setTimeout( function() {
	// 				$status.find('.saved').fadeOut(300);
	// 			}, 2000 );
	// 			/* all setTimeout is used for demo purpose only */

	// 		},
	// 		error: function( XMLHttpRequest, textStatus, errorThrown ) {
	// 			$status.find('span').hide();
	// 			$status.find('.failed').addClass('active');
	// 			console.log("AJAX ERROR: \n" + errorThrown);
	// 		}
	// 	});
	// }


	//*******************************************
	/*	TEXTAREA FOR CHAT
	/********************************************/

	// enabling shift enter for new line
	$(".textarea-chat").keydown(function (e) {
		if (e.keyCode == 13 && !e.shiftKey) {
			e.preventDefault();
			console.log('send message');
			$(this).val('');
		}
	});


	//*******************************************
	/*	DATA COMPLETENESS METER
	/********************************************/

	if ($('.completeness-meter').length > 0) {
		var cPbar = $('.completeness-progress');

		if ($('.progress-bar').length > 0) {
			cPbar.progressbar({
				display_text: 'fill',
				update: function (current_percentage) {
					$('.completeness-percentage').text(current_percentage + '%');

					if (current_percentage == 100) {
						$('.complete-info').addClass('text-success').html('<i class="ion ion-checkmark-circled"></i> Hooray, it\'s done!');
						cPbar.removeClass('progress-bar-info').addClass('progress-bar-success');
						$('.completeness-meter .editable').editable('disable');
					}
				}
			});
		}

		$.fn.editable.defaults.mode = 'inline';

		$('#complete-phone-number').on('shown', function (e, editable) {
			editable.input.$input.mask('(999) 999-9999');
		}).on('hidden', function (e, reason) {
			if (reason == 'save') {
				$(this).parent().prepend('Phone: ');
				updateProgressBar(cPbar, 10);
			}
		});
		$('#complete-sex').on('hidden', function (e, reason) {
			if (reason == 'save') {
				$(this).parent().prepend('Sex: ');
				updateProgressBar(cPbar, 10);
			}
		});
		$('#complete-birthdate').on('hidden', function (e, reason) {
			if (reason == 'save') {
				$(this).parent().prepend('Birthdate: ');
				updateProgressBar(cPbar, 10);
			}
		});
		$('#complete-nickname').on('shown', function (e, editable) {
			editable.input.$input.val('');
		}).on('hidden', function (e, reason) {
			if (reason == 'save') {
				$(this).parent().prepend('Nickname: ');
				updateProgressBar(cPbar, 10);
			}
		});

		$('.completeness-meter #complete-phone-number').editable();
		$('#complete-sex').editable({
			source: [
				{ value: 1, text: 'Male' },
				{ value: 2, text: 'Female' }
			]
		});
		$('#complete-birthdate').editable();
		$('#complete-nickname').editable();
	}

	function updateProgressBar(pbar, valueAdded) {
		pbar.attr('data-transitiongoal', parseInt(pbar.attr('data-transitiongoal')) + valueAdded).progressbar();
	}

});

// toggle function
$.fn.clickToggle = function (f1, f2) {
	return this.each(function () {
		var clicked = false;
		$(this).bind('click', function () {
			if (clicked) {
				clicked = false;
				return f2.apply(this, arguments);
			}

			clicked = true;
			return f1.apply(this, arguments);
		});
	});

}

function flipp(e, file, btnPrint) {
	$(e).flipBook({
		pdfUrl: "/archive?file=" + file,
		layout: 4,
		skin: 'dark',
		rightToLeft: true,
		lightBox: true,
		//backgroundColor: "#150000",
		lightboxBackground: 'rgba(220,225,229,0.5)',
		lightboxResetOnOpen: true,
		pageRoughness: .5,
		// pageMetalness: .4,
		lightIntensity: .6,
		lightPositionY: 400,
		shadowOpacity: .5,
		zoomMin: .8,
		// lights:false,
		btnShare: {
			enabled: false
		},
		btnPrint: {
			enabled: btnPrint
		},
		btnAutoplay: {
			enabled: false
		},
		btnDownloadPages: {
			enabled: false
		},
		btnDownloadPdf: {
			enabled: false
		},
		btnToc: {
			enabled: false
		},
		//singlePageMode:true,
		//deeplinkingEnabled: true,
	});
}