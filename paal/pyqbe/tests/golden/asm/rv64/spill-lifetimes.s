.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -176
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	sd s6, 40(sp)
	sd s7, 48(sp)
	sd s8, 56(sp)
	sd s9, 64(sp)
	sd s10, 72(sp)
	sd s11, 80(sp)
	sw a1, -64(fp)
	li t1, 0
	li t0, 0
	mv s2, t1
	mv s1, t0
.L2:
	li a1, 0
	mv s3, a0
	call makel
	sd a0, -56(fp)
	mv a0, s3
	mv s3, a0
	li a0, 0
	call makew
	sw a0, -60(fp)
	mv a0, s3
	li a1, 1
	mv s3, a0
	call makel
	sd a0, -48(fp)
	mv a0, s3
	mv s3, a0
	li a0, 1
	call makew
	sw a0, -40(fp)
	mv a0, s3
	li a1, 2
	mv s3, a0
	call makel
	sd a0, -32(fp)
	mv a0, s3
	mv s3, a0
	li a0, 2
	call makew
	sw a0, -36(fp)
	mv a0, s3
	li a1, 3
	mv s3, a0
	call makel
	sd a0, -24(fp)
	mv a0, s3
	mv s3, a0
	li a0, 3
	call makew
	mv s11, a0
	mv a0, s3
	li a1, 4
	mv s3, a0
	call makel
	mv s4, a0
	mv a0, s3
	mv s3, a0
	li a0, 4
	call makew
	mv s5, a0
	mv a0, s3
	li a1, 5
	mv s3, a0
	call makel
	mv s6, a0
	mv a0, s3
	mv s3, a0
	li a0, 5
	call makew
	mv s7, a0
	mv a0, s3
	li a1, 6
	mv s3, a0
	call makel
	mv s8, a0
	mv a0, s3
	mv s3, a0
	li a0, 6
	call makew
	mv s9, a0
	mv a0, s3
	li a1, 7
	mv s3, a0
	call makel
	mv s10, a0
	mv a0, s3
	mv s3, a0
	li a0, 7
	call makew
	mv a7, s11
	mv t1, a0
	mv a0, s3
	ld a6, -24(fp)
	lw a5, -36(fp)
	ld a4, -32(fp)
	lw a3, -40(fp)
	ld a2, -48(fp)
	lw a1, -60(fp)
	mv s3, a0
	ld a0, -56(fp)
	li t0, 64
	sub sp, sp, t0
	mv t0, sp
	add t2, t0, 56
	sext.w t1, t1
	sd t1, 0(t2)
	add t1, t0, 48
	sd s10, 0(t1)
	add t2, t0, 40
	sext.w t1, s9
	sd t1, 0(t2)
	add t1, t0, 32
	sd s8, 0(t1)
	add t2, t0, 24
	sext.w t1, s7
	sd t1, 0(t2)
	add t1, t0, 16
	sd s6, 0(t1)
	add t2, t0, 8
	sext.w t1, s5
	sd t1, 0(t2)
	add t0, t0, 0
	sd s4, 0(t0)
	call consume
	mv t6, a0
	mv a0, s3
	mv s3, t6
	li t0, -64
	sub sp, sp, t0
	li a1, 8
	mv s4, a0
	call makel
	sd a0, -56(fp)
	mv a0, s4
	mv s4, a0
	li a0, 8
	call makew
	sw a0, -60(fp)
	mv a0, s4
	li a1, 9
	mv s4, a0
	call makel
	sd a0, -48(fp)
	mv a0, s4
	mv s4, a0
	li a0, 9
	call makew
	sw a0, -40(fp)
	mv a0, s4
	li a1, 10
	mv s4, a0
	call makel
	sd a0, -32(fp)
	mv a0, s4
	mv s4, a0
	li a0, 10
	call makew
	sw a0, -36(fp)
	mv a0, s4
	li a1, 11
	mv s4, a0
	call makel
	sd a0, -24(fp)
	mv a0, s4
	mv s4, a0
	li a0, 11
	call makew
	sw a0, -16(fp)
	mv a0, s4
	li a1, 12
	mv s4, a0
	call makel
	mv s6, a0
	mv a0, s4
	mv s4, a0
	li a0, 12
	call makew
	mv s7, a0
	mv a0, s4
	li a1, 13
	mv s4, a0
	call makel
	mv s8, a0
	mv a0, s4
	mv s4, a0
	li a0, 13
	call makew
	mv s9, a0
	mv a0, s4
	li a1, 14
	mv s4, a0
	call makel
	mv s10, a0
	mv a0, s4
	mv s4, a0
	li a0, 14
	call makew
	mv s11, a0
	mv a0, s4
	li a1, 15
	mv s4, a0
	call makel
	mv s5, a0
	mv a0, s4
	mv s4, a0
	li a0, 15
	call makew
	mv t1, s5
	mv t2, a0
	mv a0, s4
	lw a7, -16(fp)
	ld a6, -24(fp)
	lw a5, -36(fp)
	ld a4, -32(fp)
	lw a3, -40(fp)
	ld a2, -48(fp)
	lw a1, -60(fp)
	mv s4, a0
	ld a0, -56(fp)
	lw s5, -64(fp)
	li t0, 64
	sub sp, sp, t0
	mv t0, sp
	add t3, t0, 56
	sext.w t2, t2
	sd t2, 0(t3)
	add t2, t0, 48
	sd t1, 0(t2)
	add t2, t0, 40
	sext.w t1, s11
	sd t1, 0(t2)
	add t1, t0, 32
	sd s10, 0(t1)
	add t2, t0, 24
	sext.w t1, s9
	sd t1, 0(t2)
	add t1, t0, 16
	sd s8, 0(t1)
	add t2, t0, 8
	sext.w t1, s7
	sd t1, 0(t2)
	add t0, t0, 0
	sd s6, 0(t0)
	call consume
	mv a1, s5
	mv t0, a0
	mv a0, s4
	li t1, -64
	sub sp, sp, t1
	add t1, s3, t0
	add s4, s2, t1
	addw s1, s1, 1
	sltu t2, s1, a1
	beqz t2, .L4
	mv s2, s4
	j .L2
.L4:
	add a0, s2, t1
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	ld s6, 40(sp)
	ld s7, 48(sp)
	ld s8, 56(sp)
	ld s9, 64(sp)
	ld s10, 72(sp)
	ld s11, 80(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type spill_lifetimes, @function
.size spill_lifetimes, .-spill_lifetimes
/* end function spill_lifetimes */

.section .note.GNU-stack,"",@progbits
